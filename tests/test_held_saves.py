"""A save another program holds when the game starts (native/save_read.h): never replaced, on every machine that keeps what a game wrote on its disks, nor
the one file of a cartridge, a console's memory or an arcade board (native/cart_save.c).

Each machine's own functions are taken from its player's source as they stand (no ROM, no engine, no window: the engine's few calls are authored
stand-ins over a buffer) and run on a file that another handle holds without sharing it. The Amstrad CPC's are native/disk_copies.inc, checked by
tools/disk_copies_selftest.py; the Amiga's disks by tests/test_amiga_floppy.py.
"""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / 'native'


def functions(source: str, *names: str) -> str:
    """These functions of a C file, whole, in this order."""
    text = (NATIVE / source).read_text(encoding='utf-8')
    found = []
    for name in names:
        match = re.search(rf'^(?:static|int) [^\n;]*\b{name}\([^;{{]*\)\s*\{{(?:[^\n]*\}}$|.*?^\}}$)', text, re.M | re.S)
        assert match, (source, name)
        found.append(match[0])
    return '\n'.join(found) + '\n'


# What every check needs: a file held as another program holds it, and what it contains.
COMMON = r'''
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "platform_io.h"
#include "save_read.h"
#include "save_misspelled.h"
#ifdef _WIN32
static HANDLE holder;
static void hold(const char *path) { wchar_t w[1024]; rr_from_utf8(path, w, 1024); holder = CreateFileW(w, GENERIC_READ, 0, NULL, OPEN_EXISTING, 0, NULL); }
static void let_go(const char *path) { (void)path; CloseHandle(holder); }
/* Open as most programs open a file they read: it can be read, not replaced. */
static void look_at(const char *path) { wchar_t w[1024]; rr_from_utf8(path, w, 1024); holder = CreateFileW(w, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL); }
static void drop_folder(const char *path) { wchar_t w[1024]; rr_from_utf8(path, w, 1024); RemoveDirectoryW(w); }
/* The file can be read, and no other can take its place. */
static void keep_in_place(const char *path) { look_at(path); }
static void free_place(const char *path) { let_go(path); }
#else
#include <sys/stat.h>
#include <unistd.h>
static void drop_folder(const char *path) { rmdir(path); }
static void hold(const char *path) { chmod(path, 0); }                    /* no such lock there: the file cannot be read */
static void let_go(const char *path) { chmod(path, 0600); }
static void folder_of(const char *path, int mode) { char folder[1200]; snprintf(folder, sizeof folder, "%s", path); *strrchr(folder, '/') = 0; chmod(folder, mode); }
static void keep_in_place(const char *path) { folder_of(path, 0500); }      /* no file of its folder can be made or renamed */
static void free_place(const char *path) { folder_of(path, 0700); }
#endif
static int failures;
#define CHECK(x) do { if (!(x)) { printf("FAIL line %d: %s\n", __LINE__, #x); failures++; } } while (0)
static void put(const char *path, const char *text) { FILE *f = fopen(path, "wb"); fwrite(text, 1, strlen(text), f); fclose(f); }
static bool holds(const char *path, const char *text) {
   char got[1024] = {0};
   FILE *f = fopen(path, "rb");
   size_t n = f ? fread(got, 1, sizeof got - 1, f) : 0;
   if (f) fclose(f);
   return f && n == strlen(text) && !memcmp(got, text, n);
}
static bool there(const char *path) { FILE *f = fopen(path, "rb"); if (f) fclose(f); return f != NULL; }
/* Can this account be kept out of a file at all? (root reads everything on Linux) */
static bool can_hold(const char *path) { put(path, "x"); hold(path); bool kept_out = !there(path); let_go(path); remove(path); return kept_out; }
'''

# The engine of a computer whose disk writes are one file: a text, "bad" for one that it refuses.
WRITES = r'''
#define PATH_CAP 1024
static char writes_path[PATH_CAP + 32];
static char machine_writes[64];
static int due;
static void *session;
static RrSaveHold writes_hold;
static int refuse(const uint8_t *data, size_t size) { return size >= sizeof machine_writes || (size == 3 && !memcmp(data, "bad", 3)); }
static int take(const uint8_t *data, size_t size) {
   if (refuse(data, size)) return 1;
   memcpy(machine_writes, data, size); machine_writes[size] = 0;
   return 0;
}
static size_t give(uint8_t **out) { size_t n = strlen(machine_writes); *out = n ? (uint8_t *)malloc(n) : NULL; if (n) memcpy(*out, machine_writes, n); return n; }
static void game_writes(const char *text) { strcpy(machine_writes, text); due = 1; }
static int was_due(void) { int now = due; due = 0; return now; }
'''

WRITES_MAIN = r'''
int main(int argc, char **argv) {
   char aside[1100];
   if (argc < 2) return 2;
   snprintf(writes_path, sizeof writes_path, "%s/disk-writes.bin", argv[1]);
   if (!can_hold(writes_path)) { printf("SKIP\n"); return 0; }
   /* no file: the first save makes it; the next start reads it */
   writes_load();
   CHECK(!machine_writes[0]);
   game_writes("mine");
   writes_tick(false);
   CHECK(holds(writes_path, "mine"));
   machine_writes[0] = 0;
   writes_load();
   CHECK(!strcmp(machine_writes, "mine"));
   /* a file that is not valid is kept aside and the game saves again */
   put(writes_path, "bad"); machine_writes[0] = 0;
   writes_load();
   snprintf(aside, sizeof aside, "%s.unusable-1", writes_path);
   CHECK(holds(aside, "bad") && !there(writes_path));
   game_writes("again");
   writes_tick(false);
   CHECK(holds(writes_path, "again"));
   /* a file held at the start: this run starts from the game's disks, and what it saves never replaces what the file holds */
   machine_writes[0] = 0;
   hold(writes_path);
   writes_load();
   let_go(writes_path);
   CHECK(!machine_writes[0]);
   CHECK_TOLD(1);
   game_writes("lost");
   writes_tick(false);
   CHECK(holds(writes_path, "again"));
   CHECK_TOLD(2);
   writes_tick(true);
   CHECK(holds(writes_path, "again"));
   AFTER
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''

# The Atari ST's save when its file cannot be replaced during play (a folder in its place): tried again by itself, and at the close.
AGAIN = r'''
#define AFTER again_checks();
static void writes_load(void);
static void writes_tick(bool now);
static void again_checks(void) {
   wchar_t folder[1100];
   writes_hold = (RrSaveHold){0};
   rr_from_utf8(writes_path, folder, 1100);
   for (int closing = 0; closing < 2; closing++) {
      remove(writes_path);
      rr_mkdir(folder);
      game_writes("late");
      writes_tick(false);
      CHECK(!holds(writes_path, "late") && writes_hold.failed);
      drop_folder(writes_path);
      if (closing) writes_tick(true);
      else for (int n = 0; n < 300; n++) writes_tick(false);
      CHECK(holds(writes_path, "late"));
      remove(writes_path);
      writes_tick(true);                          /* written once: nothing is due any more */
      CHECK(!there(writes_path));
   }
}
'''

# The Commodore 64's: known as not written until one is.
NOT_WRITTEN = r'''
#define AFTER not_written_checks();
static void writes_tick(bool now);
static void not_written_checks(void) {
   wchar_t folder[1100];
   writes_hold = (RrSaveHold){0};
   rr_from_utf8(writes_path, folder, 1100);
   remove(writes_path);
   rr_mkdir(folder);
   game_writes("late");
   writes_tick(false);
   CHECK(writes_hold.failed);
   drop_folder(writes_path);
   writes_tick(true);
   CHECK(holds(writes_path, "late") && !writes_hold.failed);
}
'''

ATARIST = r'''
static int rr_st_writes_restore(void *s, const uint8_t *data, size_t size) { (void)s; return take(data, size); }
static int rr_st_writes_refused(const void *s, const uint8_t *data, size_t size) { (void)s; return refuse(data, size); }
static size_t rr_st_writes_serialize(const void *s, uint8_t **out) { (void)s; return give(out); }
static int rr_st_writes_pending(void *s, unsigned quiet) { (void)s; (void)quiet; return was_due(); }
'''

C64 = r'''
static int rr_c64_writes_restore(void *s, const uint8_t *data, size_t size) { (void)s; return take(data, size); }
static int rr_c64_writes_refused(void *s, const uint8_t *data, size_t size) { (void)s; return refuse(data, size); }
static size_t rr_c64_writes_serialize(const void *s, uint8_t **out) { (void)s; return give(out); }
static int rr_c64_writes_pending(void *s) { (void)s; return was_due(); }
'''

MSX = r'''
#include "disk_copies.inc"
#define RR_MSX_DISKS 2
static RrDiskCopies copies;
static const uint32_t disk_sizes[RR_MSX_DISKS] = {4, 4};
static uint8_t disk_data[RR_MSX_DISKS][4];
static uint8_t disk_dirty[RR_MSX_DISKS];
static char disk_folder[1024];
static int disk_copies = 1;
static void disk_take_written(void) {}
'''

MSX_MAIN = r'''
int main(int argc, char **argv) {
   char first[1100], second[1100];
   if (argc < 2) return 2;
   snprintf(disk_folder, sizeof disk_folder, "%s", argv[1]);
   snprintf(first, sizeof first, "%s/disk-1.dsk", argv[1]);
   snprintf(second, sizeof second, "%s/disk-2.dsk", argv[1]);
   if (!can_hold(first)) { printf("SKIP\n"); return 0; }
   memcpy(disk_data, "aaaabbbb", 8);
   disks_load_copies();
   CHECK(!memcmp(disk_data, "aaaabbbb", 8));
   disk_data[1][0] = 'B'; disk_dirty[1] = 1;
   disks_save();
   CHECK(holds(second, "Bbbb") && !there(first) && !disk_dirty[1]);
   memcpy(disk_data, "aaaabbbb", 8);
   disks_load_copies();
   CHECK(!memcmp(disk_data, "aaaaBbbb", 8));
   /* disk 2's copy held at the start: the embedded disk plays, its copy is left alone, disk 1 is saved as ever */
   memcpy(disk_data, "aaaabbbb", 8);
   hold(second);
   disks_load_copies();
   let_go(second);
   CHECK(!memcmp(disk_data, "aaaabbbb", 8));
   CHECK_TOLD(1);
   disk_data[0][0] = 'A'; disk_data[1][3] = 'X'; disk_dirty[0] = disk_dirty[1] = 1;
   disks_save();
   CHECK(holds(first, "Aaaa") && holds(second, "Bbbb"));
   CHECK_TOLD(2);
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''

# The X68000's SRAM as its core reads it at the start and writes it at the end (px68k sram.c: open, else create).
X68 = r'''
unsigned rr_x68k_sram_held(void);
int rr_x68k_sram_aside(void);
void file_setcd(const char *directory);
void *file_open_c(const char *name);
void *file_create_c(const char *name);
uint32_t file_lread(void *handle, void *data, uint32_t length);
uint32_t file_lwrite(void *handle, const void *data, uint32_t length);
short file_close(void *handle);
enum { SRAM = 0x4000 };
static uint8_t bytes[SRAM + 8], got[SRAM + 8];
static bool of(const char *path, char text, size_t size) {      /* the file is `size` of this byte */
   FILE *f = fopen(path, "rb");
   const size_t n = f ? fread(got, 1, sizeof got, f) : 0;
   if (f) fclose(f);
   memset(bytes, text, sizeof bytes);
   return f && n == size && !memcmp(got, bytes, n);
}
static void make(const char *path, char text, size_t size) { FILE *f = fopen(path, "wb"); memset(bytes, text, sizeof bytes); fwrite(bytes, 1, size, f); fclose(f); }
/* The core at its start and at its end. */
static bool reads(char text) {
   void *f = file_open_c("sram.dat");
   const bool read = f && file_lread(f, got, SRAM) == SRAM && got[0] == text && got[SRAM - 1] == text;
   if (f) file_close(f);
   return read;
}
static void writes(char text) {
   void *f = file_open_c("sram.dat");
   if (!f) f = file_create_c("sram.dat");
   memset(bytes, text, sizeof bytes);
   if (f) { file_lwrite(f, bytes, SRAM); file_close(f); }
}
int main(int argc, char **argv) {
   char sram[1100], aside[1200];
   if (argc < 2) return 2;
   snprintf(sram, sizeof sram, "%s/sram.dat", argv[1]);
   if (!can_hold(sram)) { printf("SKIP\n"); return 0; }
   file_setcd(argv[1]);
   CHECK(!file_open_c("sram.dat") && !rr_x68k_sram_aside());
   writes('m');
   CHECK(of(sram, 'm', SRAM) && reads('m'));
   /* cut short, or longer: no SRAM of this machine. Set aside whole, the machine starts on an empty one and saves again */
   const size_t sizes[] = {100, SRAM - 1, SRAM + 1, 0};
   for (unsigned n = 0; n < 4; n++) {
      make(sram, 'c', sizes[n]);
      CHECK(!file_open_c("sram.dat"));
      snprintf(aside, sizeof aside, "%s.unusable-%u", sram, n + 1);
      CHECK(of(aside, 'c', sizes[n]) && !there(sram) && rr_x68k_sram_aside());
      CHECK_TOLD(0);
      writes('n');
      CHECK(of(sram, 'n', SRAM) && of(aside, 'c', sizes[n]) && reads('n'));
   }
#ifdef _WIN32
   /* half of it, that a program is still copying there: it cannot be moved, and it is held */
   make(sram, 'h', 100);
   look_at(sram);
#else
   hold(sram);
#endif
   CHECK(!file_open_c("sram.dat"));
   let_go(sram);
   CHECK_TOLD(1);
   writes('l');
#ifdef _WIN32
   CHECK(of(sram, 'h', 100));
#else
   CHECK(of(sram, 'n', SRAM));
#endif
   CHECK_TOLD(1);
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''

# The one file of the cartridges, the consoles' memories and the arcade boards, with a format that sets a damaged file aside and one that does not.
CART = r'''
#include "cart_save.h"
#ifdef _WIN32
static DWORD WINAPI soon(void *path) { Sleep(500); let_go(path); return 0; }
static void let_go_soon(char *path) { CloseHandle(CreateThread(NULL, 0, soon, path, 0, NULL)); }
#else
#include <pthread.h>
static void *soon(void *path) { usleep(500000); let_go(path); return NULL; }
static void let_go_soon(char *path) { pthread_t thread; pthread_create(&thread, NULL, soon, path); pthread_detach(thread); }
#endif
static uint8_t memory[8], saved[8], observed[8];
static int given;
static const uint8_t *install(void *context, const uint8_t *payload) { (void)context; if (payload) { memcpy(memory, payload, 8); given++; } return memory; }
static uint8_t before[256], after[256];
static size_t bytes_of(const char *path, uint8_t *out) { FILE *f = fopen(path, "rb"); size_t n = f ? fread(out, 1, 256, f) : 0; if (f) fclose(f); return n; }
int main(int argc, char **argv) {
   char path[1100], folder[1100];
   wchar_t wide[1100];
   if (argc < 2) return 2;
   for (unsigned flags = 0; flags <= RR_CART_SAVE_SET_ASIDE; flags++) {
      const RrCartSaveFormat format = {{'R','R','T','E','S','T','1',0}, flags, 8, 0, 16};
      static RrCartSave save;
      save.format = &format; save.saved = saved; save.observed = observed;
      snprintf(path, sizeof path, "%s/%u.rrsram", argv[1], flags);
      rr_from_utf8(path, wide, 1100);
      if (!can_hold(path)) { printf("SKIP\n"); return 0; }
      memset(memory, 0, 8); given = 0;
      CHECK(rr_cart_save_open(&save, wide, 8, NULL, install, NULL) && !save.notice && !given);       /* no file: a new save */
      memcpy(memory, "progress", 8);
      CHECK(rr_cart_save_flush(&save, memory, 8, NULL, 9000, true));
      const size_t size = bytes_of(path, before);
      CHECK(size == 120);
      /* a save that cannot be written (a folder where it is staged): to be told until a later try succeeds, the file as it was; a match's end has its own word */
      snprintf(folder, sizeof folder, "%s.%lu.tmp", path, (unsigned long)rr_process_id());
      wchar_t staged[1100];
      rr_from_utf8(folder, staged, 1100);
      rr_mkdir(staged);
      memcpy(memory, "no place", 8);
      CHECK(!rr_cart_save_commit(&save, memory, 8, NULL) && !save.notice);
      CHECK(rr_cart_save_flush(&save, memory, 8, NULL, 20000, false) && !save.notice);          /* still changing: not tried */
      CHECK(!rr_cart_save_flush(&save, memory, 8, NULL, 22500, false) && save.notice == RR_CART_SAVE_NOTICE_FAILED);
      CHECK(rr_cart_save_flush(&save, memory, 8, NULL, 23500, false) && save.notice == RR_CART_SAVE_NOTICE_FAILED);
      CHECK(bytes_of(path, after) == size && !memcmp(before, after, size));
      drop_folder(folder);
      CHECK(rr_cart_save_flush(&save, memory, 8, NULL, 40000, false) && !save.notice && bytes_of(path, after) == size && memcmp(before, after, size));
      memcpy(memory, "progress", 8);
      CHECK(rr_cart_save_flush(&save, memory, 8, NULL, 50000, true) && bytes_of(path, after) == size && !memcmp(before, after, size));
      /* held for the whole start: the game plays, nothing is written over the file, whatever becomes of it since */
      memset(memory, 0, 8);
      hold(path);
      CHECK(!rr_cart_save_open(&save, wide, 8, NULL, install, NULL) && save.notice == RR_CART_SAVE_NOTICE_HELD && !rr_cart_save_active(&save) && !given);
      let_go(path);
      memcpy(memory, "nothing!", 8);
      CHECK(!rr_cart_save_commit(&save, memory, 8, NULL));
      CHECK(bytes_of(path, after) == size && !memcmp(before, after, size));
      /* free at the start, held when the match ends: tried for two seconds, and the file stays as it was; let go meanwhile, it is written */
      CHECK(rr_cart_save_open(&save, wide, 8, NULL, install, NULL));
      memcpy(memory, "match...", 8);
      hold(path);
      CHECK(!rr_cart_save_commit(&save, memory, 8, NULL));
      let_go(path);
      CHECK(bytes_of(path, after) == size && !memcmp(before, after, size));
      hold(path);
      let_go_soon(path);
      CHECK(rr_cart_save_commit(&save, memory, 8, NULL) && bytes_of(path, after) == size && memcmp(before, after, size));
      snprintf(folder, sizeof folder, "%s.bak", path);
      CHECK(bytes_of(folder, after) == size && !memcmp(before, after, size));
#ifdef _WIN32
      /* only read by another program when the match ends: the same tries, and the .bak keeps its place until the new save has its own */
      static uint8_t kept[256], older[256];
      CHECK(bytes_of(path, kept) == size && bytes_of(folder, older) == size && memcmp(kept, older, size));
      memcpy(memory, "match #2", 8);
      look_at(path);
      CHECK(!rr_cart_save_commit(&save, memory, 8, NULL));
      let_go(path);
      CHECK(bytes_of(path, after) == size && !memcmp(kept, after, size) && bytes_of(folder, after) == size && !memcmp(older, after, size));
      look_at(path);
      let_go_soon(path);
      CHECK(rr_cart_save_commit(&save, memory, 8, NULL) && bytes_of(path, after) == size && memcmp(kept, after, size));
      CHECK(bytes_of(folder, after) == size && !memcmp(kept, after, size));
#endif
      memcpy(memory, "progress", 8);
      CHECK(rr_cart_save_flush(&save, memory, 8, NULL, 9000, true));
      given = 0;
      /* let go half a second later: read as ever */
      hold(path);
      let_go_soon(path);
      CHECK(rr_cart_save_open(&save, wide, 8, NULL, install, NULL) && !save.notice && given == 1 && !memcmp(memory, "progress", 8));
      CHECK(rr_cart_save_flush(&save, memory, 8, NULL, 9000, true) && bytes_of(path, after) == size && !memcmp(before, after, size));
      /* half of a save, that a program is still copying there: not valid, and it cannot be set aside while it is open. The kit must know it */
      FILE *half = fopen(path, "wb");
      fwrite(before, 1, size / 2, half); fclose(half);
#ifdef _WIN32
      look_at(path);
      CHECK(!rr_cart_save_open(&save, wide, 8, NULL, install, NULL) && save.notice == (flags ? RR_CART_SAVE_NOTICE_OFF : RR_CART_SAVE_NOTICE_LEFT));
      let_go(path);
      CHECK(bytes_of(path, after) == size / 2);
#else
      if (!flags) CHECK(!rr_cart_save_open(&save, wide, 8, NULL, install, NULL) && save.notice == RR_CART_SAVE_NOTICE_LEFT && bytes_of(path, after) == size / 2);
#endif
      /* a folder in its place cannot be read either: left there */
      snprintf(folder, sizeof folder, "%s/folder-%u", argv[1], flags);
      rr_from_utf8(folder, wide, 1100);
      rr_mkdir(wide);
      CHECK(!rr_cart_save_open(&save, wide, 8, NULL, install, NULL) && save.notice == RR_CART_SAVE_NOTICE_HELD && rr_exists(wide));
   }
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''

# The Neo Geo (NVRAM and memory card) and the CPS-1.5 and CPS-2 boards (EEPROM) keep a file of their own beside the game: the same start, the same end of a match.
BOARD = CART[CART.index('#ifdef _WIN32'):CART.index('static uint8_t memory[8]')] + r'''
static uint8_t before[70000], after[70000];
static size_t bytes_of(const char *path, uint8_t *out) { FILE *f = fopen(path, "rb"); size_t n = f ? fread(out, 1, 70000, f) : 0; if (f) fclose(f); return n; }
#define SAME(path) (bytes_of(path, after) == size && !memcmp(before, after, size))
int main(void) {
   wchar_t wide[32768];
   char path[4096], probe[4200];
   BLANK();
   CHECK(PATH(wide, 32768) && rr_to_utf8(wide, path, sizeof path));
   CHECK(BEGIN && !HELD);                                         /* no file: a new save */
   CHANGE(1);
   CHECK(CLOSE && !HELD);
   const size_t size = bytes_of(path, before);
   CHECK(size == FILE_BYTES);
   snprintf(probe, sizeof probe, "%s.probe", path);
   if (!can_hold(probe)) { printf("SKIP\n"); return 0; }
   /* held for the whole start: the board starts blank, nothing is written over the file */
   BLANK();
   hold(path);
   CHECK(!BEGIN && HELD && !ASIDE && VALUE == 0xff);
   let_go(path);
   CHANGE(2);
   CHECK(!COMMIT && !CLOSE && SAME(path));
   /* let go half a second later: read as ever, and written as ever */
   BLANK();
   hold(path);
   let_go_soon(path);
   CHECK(BEGIN && !HELD && VALUE == 1 && CLOSE && SAME(path));
   /* free at the start, held when the match ends, then let go meanwhile */
   BLANK();
   CHECK(BEGIN && VALUE == 1);
   CHANGE(3);
   hold(path);
   CHECK(!COMMIT);
   let_go(path);
   CHECK(SAME(path));
   hold(path);
   let_go_soon(path);
   CHECK(COMMIT && bytes_of(path, after) == size && memcmp(before, after, size));
#ifdef _WIN32
   /* only read by another program when the match ends: the same tries, and the .bak keeps its place until the new save has its own */
   static uint8_t kept[70000], older[70000];
   snprintf(probe, sizeof probe, "%s.bak", path);
   CHECK(bytes_of(path, kept) == size && bytes_of(probe, older) == size && memcmp(kept, older, size));
   CHANGE(5);
   look_at(path);
   CHECK(!COMMIT);
   let_go(path);
   CHECK(bytes_of(path, after) == size && !memcmp(kept, after, size) && bytes_of(probe, after) == size && !memcmp(older, after, size));
   look_at(path);
   let_go_soon(path);
   CHECK(COMMIT && bytes_of(path, after) == size && memcmp(kept, after, size));
   CHECK(bytes_of(probe, after) == size && !memcmp(kept, after, size));
#endif
   CLOSE;
   /* a damaged file is not a held one: set aside whole, and the game saves again, at a match's end too */
   FILE *f = fopen(path, "r+b");
   fseek(f, (long)size - 1, SEEK_SET); fputc(0x55, f); fclose(f);
   bytes_of(path, before);
   BLANK();
   snprintf(probe, sizeof probe, "%s.unusable-1", path);
   CHECK(BEGIN && !HELD && ASIDE && VALUE == 0xff && !there(path) && SAME(probe));
   CHANGE(4);
   CHECK(COMMIT && CLOSE && there(path) && SAME(probe));
   BLANK();
   CHECK(BEGIN && !ASIDE && VALUE == 4 && CLOSE);
   /* one that cannot be set aside, a program reading it (half of a newer one, being copied there): left alone, as a held one */
   f = fopen(path, "r+b");
   fseek(f, (long)size - 1, SEEK_SET); fputc(0x55, f); fclose(f);
   bytes_of(path, before);
   keep_in_place(path);
   BLANK();
   CHECK(!BEGIN && HELD && !ASIDE && VALUE == 0xff);
   free_place(path);
   CHANGE(5);
   CHECK(!COMMIT && !CLOSE && SAME(path));
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''
NEOGEO = r'''
#include "geo.h"
#include "neogeo_persistence.h"
bool rr_ng_session_save_commit(void);
struct Boards ngsys;
#define PATH rr_ng_persist_path
#define BEGIN rr_ng_persist_begin(true)
#define HELD rr_ng_persist_held()
#define ASIDE rr_ng_persist_aside()
#define CLOSE rr_ng_persist_close()
#define COMMIT rr_ng_session_save_commit()
#define VALUE ngsys.nvram[512]
#define BLANK() (memset(ngsys.nvram, 0xff, sizeof ngsys.nvram), memset(ngsys.memcard, 0xff, sizeof ngsys.memcard))
#define CHANGE(v) (rr_ng_persist_activity(true), ngsys.nvram[512] = (v))
#define FILE_BYTES (128 + 65536 + 2048)
'''
CPS = r'''
#include "cps1_eeprom.h"
#include "cps1_persistence.h"
static cps1_eeprom chip;
size_t cps1_eeprom_size(void) { return CPS1_EEPROM_BYTES; }
const uint8_t *cps1_eeprom_data(void) { return chip.data; }
int cps1_eeprom_load(const uint8_t *data, size_t size) { if (size != CPS1_EEPROM_BYTES) return 0; memcpy(chip.data, data, size); chip.changed = 0; return 1; }
int cps1_eeprom_changed(void) { return cps1_eeprom_take_changed(&chip); }
#define PATH rr_cps1_save_path
#define BEGIN rr_cps1_save_begin()
#define HELD rr_cps1_save_held()
#define ASIDE rr_cps1_save_aside()
#define CLOSE rr_cps1_save_close()
#define COMMIT rr_cps1_save_commit()
#define VALUE chip.data[3]
#define BLANK() cps1_eeprom_reset(&chip, 12)
#define CHANGE(v) (chip.data[3] = (v), chip.changed = 1)
#define FILE_BYTES (96 + CPS1_EEPROM_BYTES)
'''

# A game started from a network share: the folders of its path are made one after the other, and the share's first two (\\server, \\server\share) are
# refused without « already there ». \\.\C:\... and \\?\C:\... have that shape, and need no share.
SHARE = CART[:CART.index('#ifdef')] + CART[CART.index('static uint8_t memory[8]'):CART.index('static uint8_t before')] + r'''
int main(int argc, char **argv) {
   wchar_t folder[1100], path[1200];
   if (argc < 2 || !rr_from_utf8(argv[1], folder, 1100)) return 2;
   for (wchar_t *c = folder; *c; c++) if (*c == L'/') *c = L'\\';
   static const wchar_t *const there[] = {L"\\\\no-such-server.invalid", L"\\\\?", L"\\\\?\\UNC", L"\\\\?\\UNC\\no-such-server.invalid"};
   for (int n = 0; n < 4; n++) CHECK(rr_mkdir(there[n]));
   CHECK(rr_mkdir(folder));
   swprintf(path, 1200, L"%ls\\no\\such", folder);
   CHECK(!rr_mkdir(path));
   static const RrCartSaveFormat format = {{'R','R','T','E','S','T','1',0}, 0, 8, 0, 16};
   static const wchar_t *const roots[] = {L"", L"\\\\.\\", L"\\\\?\\"};
   for (int n = 0; n < 3; n++) {
      static RrCartSave save;
      memset(&save, 0, sizeof save);
      save.format = &format; save.saved = saved; save.observed = observed;
      swprintf(path, 1200, L"%ls%ls\\%d\\datas\\saves\\game.sav", roots[n], folder, n);
      memset(memory, 0, 8); given = 0;
      CHECK(rr_cart_save_open(&save, path, 8, NULL, install, NULL) && !given);
      memcpy(memory, "progress", 8);
      CHECK(rr_cart_save_flush(&save, memory, 8, NULL, 9000, true) && rr_exists(path));
      memset(memory, 0, 8);
      CHECK(rr_cart_save_open(&save, path, 8, NULL, install, NULL) && given == 1 && !memcmp(memory, "progress", 8));
   }
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''

# The MSX's end of a match, its own functions as they stand: the cartridge's SRAM (msx_sram.c over cart_save.c) and the copies of its disks (disk_copies.inc).
MSX_HEAD = CART[CART.index('#include "cart_save.h"'):CART.index('static uint8_t memory[8]')] + r'''
#include "msx_sram.h"
#include "disk_copies.inc"
#define RR_MSX_DISKS 2
enum { DISK = 512 };
static const uint32_t disk_sizes[RR_MSX_DISKS] = {DISK, DISK};
static uint8_t disk_data[RR_MSX_DISKS][DISK], disk_dirty[RR_MSX_DISKS], sram_bytes[2048], msx_session_held[4096];
static size_t sram_size = sizeof sram_bytes, msx_session_held_size;
static int disk_copies;
static char disk_folder[1024];
static uint64_t SDL_GetTicks64(void) { return 60000; }
static void disk_take_written(void) {}
static int disk_dirty_any(void) { return disk_dirty[0] || disk_dirty[1]; }
'''
MSX_END = r'''
static uint8_t after[4096];
static bool holds_byte(const char *path, size_t header, size_t size, uint8_t value) {
   FILE *f = fopen(path, "rb"); const size_t n = f ? fread(after, 1, sizeof after, f) : 0; if (f) fclose(f);
   return n == header + size && after[header] == value && after[n - 1] == value;
}
int main(int argc, char **argv) {
   char path[2][1100], backup[2][1200];
   wchar_t wide[1100];
   if (argc < 2) return 2;
   rr_from_utf8(argv[1], wide, 1100); rr_mkdir(wide);
   snprintf(disk_folder, sizeof disk_folder, "%s", argv[1]);
   snprintf(path[1], 1100, "%s/disk-1.dsk", argv[1]);
   wchar_t own[32768]; char *slash;
   CHECK(msx_sram_path(own, 32768) && rr_to_utf8(own, path[0], 1100));       /* the end of a match writes the game's own file */
   if ((slash = strrchr(path[0], '.')) == NULL) return 2;
   for (int n = 0; n < 2; n++) snprintf(backup[n], 1200, "%s.bak", path[n]);
   if (!can_hold(path[1])) { printf("SKIP\n"); return 0; }
   const size_t header[2] = {112, 0}, size[2] = {sizeof sram_bytes, DISK};
   for (int n = 0; n < 2; n++) {
      memset(sram_bytes, 1, sizeof sram_bytes); memset(disk_data, 1, sizeof disk_data);
      msx_sram_open(own, sram_bytes, sizeof sram_bytes);
      disks_load_copies(); disk_copies = 1;
      disk_dirty[0] = 1; disks_save();
      sram_bytes[0] ^= 1; msx_sram_flush(0, true); sram_bytes[0] ^= 1; msx_sram_flush(1, true);
      CHECK(holds_byte(path[n], header[n], size[n], 1));
      /* the match changed them. Held throughout: both files as they were, and the host is told */
      memset(sram_bytes, 2, sizeof sram_bytes); memset(disk_data, 2, sizeof disk_data); disk_dirty[0] = 1;
      hold(path[n]);
      CHECK(!msx_session_save_commit());
      let_go(path[n]);
      CHECK(holds_byte(path[n], header[n], size[n], 1) && !there(backup[n]));
      /* let go half a second later: written, the one before kept */
      disk_dirty[0] = 1;
      hold(path[n]);
      let_go_soon(path[n]);
      CHECK(msx_session_save_commit());
      CHECK(holds_byte(path[n], header[n], size[n], 2) && holds_byte(backup[n], header[n], size[n], 1));
#ifdef _WIN32
      /* the same with a program that only reads it; one that keeps it open costs the .bak nothing */
      memset(sram_bytes, 3, sizeof sram_bytes); memset(disk_data, 3, sizeof disk_data); disk_dirty[0] = 1;
      look_at(path[n]);
      CHECK(!msx_session_save_commit());
      let_go(path[n]);
      CHECK(holds_byte(path[n], header[n], size[n], 2) && holds_byte(backup[n], header[n], size[n], 1));
      disk_dirty[0] = 1;
      look_at(path[n]);
      let_go_soon(path[n]);
      CHECK(msx_session_save_commit());
      CHECK(holds_byte(path[n], header[n], size[n], 3) && holds_byte(backup[n], header[n], size[n], 2));
#endif
      disk_dirty[0] = 0;
      for (int k = 0; k < 2; k++) { remove(path[k]); remove(backup[k]); }
   }
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''

# The host's own file at the end of a match, for the machines that write it themselves: the .bak keeps its place until the new save has its own.
END_MAIN = r'''
int main(int argc, char **argv) {
   static char file[1100], backup[1200], left[3][1300];
   if (argc < 2) return 2;
   snprintf(file, sizeof file, "%s/save.bin", argv[1]);
   snprintf(backup, sizeof backup, "%s.bak", file);
   snprintf(left[0], 1300, "%s.tmp", file);
   snprintf(left[1], 1300, "%s.%lu.tmp", file, (unsigned long)rr_process_id());
   snprintf(left[2], 1300, "%s.%lu.tmp", backup, (unsigned long)rr_process_id());
   if (!can_hold(file)) { printf("SKIP\n"); return 0; }
   SET_FILE(file);
   /* no file yet: written, nothing to keep */
   MEMORY("one");
   CHECK(COMMIT && holds(file, "one") && !there(backup));
   /* the save of an earlier match is the .bak; this one's cannot take its place: both stay as they were */
   put(backup, "old");
   MEMORY("two");
   keep_in_place(file);
   CHECK(!COMMIT);
   free_place(file);
   CHECK(holds(file, "one") && holds(backup, "old"));
   for (int n = 0; n < 3; n++) CHECK(!there(left[n]));
   /* the place free again: written, the one before kept */
   CHECK(COMMIT && holds(file, "two") && holds(backup, "one"));
   /* held for good: the same */
   MEMORY("six");
   hold(file);
   CHECK(!COMMIT);
   let_go(file);
   CHECK(holds(file, "two") && holds(backup, "one"));
   for (int n = 0; n < 3; n++) CHECK(!there(left[n]));
   /* it became something else during the match, half of a newer one or another file: left as it is, and it does not take the place of the last good .bak */
   put(file, NOT_A_SAVE);
   CHECK(!COMMIT && holds(file, NOT_A_SAVE) && holds(backup, "one"));
   for (int n = 0; n < 3; n++) CHECK(!there(left[n]));
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''
ONE_FILE_END = r'''
static struct { char commit_path[PATH_CAP + 32]; bool save_kept; } sa;
#define SET_FILE(path) snprintf(sa.commit_path, sizeof sa.commit_path, "%s", path)
#define MEMORY(text) strcpy(machine_writes, text)
#define NOT_A_SAVE "bad"
'''
X68_END = r'''
enum { X_SAVE_SRAM = 3, RRHK_SESSION_MAX_SAVE = 64 };
static uint8_t image[1], *x_save = image;
static bool x_session_started = true, media_opened = true;
static char memory[4], own[1100];
#define SET_FILE(path) snprintf(own, sizeof own, "%s", path)
#define MEMORY(text) strcpy(memory, text)
#define COMMIT x_session_save_commit()
#define NOT_A_SAVE "tw"
static unsigned rr_x68k_sram_held(void) { return 0; }
static const char *rr_x68k_disk_name(unsigned n) { (void)n; return NULL; }
static const char *rr_x68k_disk_path(unsigned n) { (void)n; return NULL; }
static size_t rr_x68k_disk_final(unsigned n, unsigned char *out, size_t room) { (void)n; (void)out; (void)room; return 0; }
static void rr_x68k_sram_file_bytes(uint8_t *out) { memcpy(out, memory, 3); }
static void rr_x68k_sram_path(char *out, size_t size) { snprintf(out, size, "%s", own); }
'''
PSX_END = r'''
#define FNV_BASIS 0
#define RR_PSX_CARD_LIMIT 64u
static uint8_t memory[4];
static uint64_t card_hash;
static wchar_t card_path[4096];
static void *session;
#define SET_FILE(path) rr_from_utf8(path, card_path, 4096)
#define MEMORY(text) memcpy(memory, text, 3)
#define COMMIT rr_psx_host_card_commit()
#define NOT_A_SAVE "two and more"
static RrSaveHold card_hold;
static uint8_t *rr_psx_card(void *s, size_t *size) { (void)s; *size = 3; return memory; }
static uint64_t fnv(const uint8_t *data, size_t size, uint64_t hash) { (void)data; (void)size; return hash; }
'''
# The first frames of a computer whose save was set aside: the kit's notice, then the machine's own frame, in the kit's order (rrhk_main.c: begin_frame, then
# run_frame). One line of text: whatever is said later takes the place of what was there.
FIRST_FRAMES = r'''
typedef uint64_t Uint64;
typedef struct { char status[128]; Uint64 status_until; } RrhkUi;
typedef struct { unsigned (*save_notice)(void); } RrhkMachine;
enum { RRHK_SAVE_ASIDE = 1, RRHK_SAVE_OFF, RRHK_SAVE_IN_USE, RRHK_SAVE_LEFT, RRHK_SAVE_FAILED, SDL_SCANCODE_F5 = 1, KMOD_NONE = 0 };
static RrhkUi ui;
static Uint64 now;
static struct { bool save_told, save_failed_told, load_due, retry; Uint64 failed_for, failed_at, failed_frame; } resume;
static struct { Uint64 frame; } run;
#define RRHK_SAVE_FAILED_MS 12000
static struct { bool windowed; } ca = {true};
static struct { bool port1, save_kept; char commit_path[8]; } sa;
static const char *rrhk_swap_key_text(const char *text, char *out, size_t size) { (void)out; (void)size; return text; }
static RrSaveHold writes_hold;
static void *session;
static bool rrc_start_told, starting, want_eject, want_swap, swap_drive, fast_forward;
static int swap_direction, disks;
static const RrhkUi *rrhk_ui(void) { return &ui; }
static Uint64 SDL_GetTicks64(void) { return now; }
static void rrhk_notice(const char *text, Uint64 milliseconds) { snprintf(ui.status, sizeof ui.status, "%s", text); ui.status_until = now + milliseconds; }
static const char *rr_tr(const char *text) { return text; }
static bool rrhk_start_help(void) { return true; }
static bool rrhk_session_active(void) { return false; }
static bool rrhk_session_waiting(void) { return false; }
static bool rrhk_session_guest(void) { return false; }
static bool rrc_session(void) { return false; }
static void rrhk_save_held(bool whole) { (void)whole; }
static void c_keys_hint(char *text, size_t size) { snprintf(text, size, "keys"); }
'''
FIRST_FRAMES_MAIN = r'''
static bool reads(const char *text) { return !strcmp(ui.status, text) && now < ui.status_until; }
/* A start of the game, 300 frames: how many of them show `text`. */
static int seen(bool aside, bool held, const char *text) {
   const RrhkMachine machine = {NOTICE};
   int frames = 0;
   memset(&resume, 0, sizeof resume); ui.status[0] = 0; rrc_start_told = false; now = 1000;
   writes_hold = (RrSaveHold){held, held, aside};
   for (int n = 0; n < 300; n++, now += 20) { resume_save_notice(&machine); FRAME(); frames += reads(text); }
   return frames;
}
int main(void) {
   disks = 2;                                                                       /* a game that has its hint */
   CHECK(seen(false, false, HINT) == 300);
   CHECK(seen(true, false, "Save unreadable: set aside") == 300);
   sa.port1 = true;                                                                /* the Commodore 64's hint that no option silences */
   CHECK(seen(true, false, "Save unreadable: set aside") == 300);
   sa.port1 = false; starting = true;                                              /* and its start sequence */
   CHECK(seen(true, false, "Save unreadable: set aside") == 300);
   /* later in the game, a save that cannot be written now and then, for ten seconds each time (cart_save.c tries again after ten): not a word. One that
    * lasts: said once, after twelve seconds, however often it is tried and whatever becomes of it since, over a file set aside before too */
   starting = false;
   for (int aside = 0; aside < 2; aside++) {
      const RrhkMachine machine = {NOTICE};
      int told = 0;
      seen(aside, false, "");
      for (int n = 0; n < 9000; n++, now += 20) {
         ui.status[0] = 0;
         writes_hold.failed = n < 3000 ? n % 1000 >= 480 && n % 1000 < 980 : n < 5000 || n >= 6000;
         run.frame++;
         resume_save_notice(&machine); FRAME();
         told += reads("Save not updated");
         CHECK(told == (n >= 3000 + 600));
      }
   }
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''

# The PlayStation's card at the start and during play: its own functions over a 16-byte card.
PSX_CARD = r'''
#define FNV_BASIS 0
static uint8_t memory[16];
static uint64_t card_hash;
static wchar_t card_path[4096];
static int matched, effects_allowed = 1;
static void *session;
static uint8_t *rr_psx_card(void *s, size_t *size) { (void)s; *size = sizeof memory; return memory; }
static uint64_t fnv(const uint8_t *data, size_t size, uint64_t hash) { while (size--) hash = hash * 31 + *data++; return hash; }
static int card_write(const uint8_t *card, size_t size);
'''
PSX_CARD_MAIN = r'''
#define GOOD "sixteen letters!"
/* A new run of the game: the core's empty card, then the file as it is found. */
static void start(void) {
   memset(memory, 0, sizeof memory);
#ifndef OLD
   card_hold = (RrSaveHold){0}; card_aside = 0;
#endif
   card_sync(1);
}
static void game_saves(const char *text) { memcpy(memory, text, sizeof memory); card_sync(0); }
static bool blank(void) { static const uint8_t none[16]; return !memcmp(memory, none, 16); }
int main(int argc, char **argv) {
   static char file[1100], aside[1200];
   if (argc < 2) return 2;
   snprintf(file, sizeof file, "%s/card.mcr", argv[1]);
   snprintf(aside, sizeof aside, "%s.unusable-1", file);
   rr_from_utf8(file, card_path, 4096);
   if (!can_hold(file)) { printf("SKIP\n"); return 0; }
   start();                                              /* no card yet */
   CHECK(blank() && !rr_psx_card_notice());
   game_saves(GOOD);
   CHECK(holds(file, GOOD));
   start();
   CHECK(!memcmp(memory, GOOD, 16) && !rr_psx_card_notice());
   /* a good card that cannot be read now: left where it is, for the whole run, the session opened again included */
   hold(file);
   start();
   CHECK(blank() && rr_psx_card_notice() == 3);
   let_go(file);
   CHECK(holds(file, GOOD) && !there(aside));
   game_saves("lost, and told ");
   card_sync(1);
   game_saves("lost once more ");
   CHECK(holds(file, GOOD) && !there(aside) && rr_psx_card_notice() == 3);
#ifdef _WIN32
   /* the same when the program lets the file be renamed, but not read */
   HANDLE other = CreateFileW(card_path, GENERIC_READ, FILE_SHARE_DELETE, NULL, OPEN_EXISTING, 0, NULL);
   start();
   CloseHandle(other);
   CHECK(holds(file, GOOD) && !there(aside) && rr_psx_card_notice() == 3);
#endif
   /* read whole and not a card: set aside, the game saves again; the notice stays when the session opens again before a frame */
   put(file, "half a c");
   start();
   card_sync(1);
   CHECK(blank() && holds(aside, "half a c") && !there(file) && rr_psx_card_notice() == 1);
   game_saves(GOOD);
   CHECK(holds(file, GOOD));
   /* a card that cannot be written (a folder where it is staged): to be told, tried again at the next change of the picture, then no more to tell */
   char staged[1200];
   wchar_t folder[1200];
   snprintf(staged, sizeof staged, "%s.tmp", file);
   rr_from_utf8(staged, folder, 1200);
   start();
   rr_mkdir(folder);
   game_saves("the next letters");
   CHECK(holds(file, GOOD) && rr_psx_card_notice() == 5);
   drop_folder(staged);
   card_sync(0);
   CHECK(holds(file, "the next letters") && !rr_psx_card_notice());
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''

# What a Neo Geo's player is told when the game closes: main and its messages, over a save file that answers as told.
NEOGEO_CLOSE = r'''
static int headless, persistent_load_failed, save_failed, closes, held, boxes;
static char said[256];
static bool rr_ng_persist_close(void) { return closes; }
static bool rr_ng_persist_held(void) { return held; }
enum { SDL_MESSAGEBOX_WARNING, SDL_MESSAGEBOX_ERROR };
static void SDL_ShowSimpleMessageBox(int kind, const char *title, const char *text, void *window) { (void)kind; (void)title; (void)window; boxes++; snprintf(said, sizeof said, "%s", text); }
static int save_told;
'''
NEOGEO_CLOSE_MAIN = r'''
/* One run to its end: `started`, the game was played. What main answers. */
static int run(bool started, bool saved, bool damaged, bool in_use) {
   closes = saved; persistent_load_failed = damaged || in_use; held = in_use;
   save_failed = save_told = boxes = 0; said[0] = 0;
   if (started) close_save();
   const int result = started && !save_failed ? 0 : 3;
   tell_failure(result, headless ? 5 : 1);
   return result;
}
int main(void) {
   CHECK(run(true, true, false, false) == 0 && !boxes);                 /* an ordinary session */
   CHECK(run(true, false, true, false) == 0 && !boxes);                 /* a save without a place, told at the start: the game was played, nothing to add */
   CHECK(run(true, false, false, true) == 0 && !boxes);                 /* one held by another program */
   CHECK(run(true, false, false, false) == 3 && boxes == 1 && strstr(said, "could not be saved"));      /* a real failure: said once, and it is not one to start */
   CHECK(run(false, true, false, false) == 3 && boxes == 1 && strstr(said, "Unable to start"));
   headless = 1;
   CHECK(run(true, false, true, false) == 3 && !boxes);                 /* a check of the conversion hears of it by the exit code, as before */
   CHECK(run(true, false, false, true) == 0 && !boxes);
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
'''


# A save that a game made before 1.20.0 left in the misspelled folder of `path` (Windows, native/save_misspelled.h), and the same held. For the machines that look for one.
MISSPELLED = r'''
#ifdef _WIN32
static wchar_t wrong[1200];
static bool leave_misspelled(const char *path, const char *text) {        /* false: one spelling only on this PC */
   wchar_t right[1200], part[1200];
   if (!rr_from_utf8(path, right, 1200) || !rr_save_misspelled(right, rr_system_code_page(), wrong, 1200)) return false;
   for (const wchar_t *p = wrong; (p = wcspbrk(p, L"\\/")) != NULL; p++) {
      if (p == wrong) continue;
      wcscpy(part, wrong); part[p - wrong] = 0;
      if (!rr_exists(part)) rr_mkdir(part);
   }
   FILE *f = rr_fopen(wrong, L"wb");
   CHECK(f != NULL);
   if (f) { fputs(text, f); fclose(f); }
   return true;
}
static void hold_misspelled(void) { holder = CreateFileW(wrong, GENERIC_READ, 0, NULL, OPEN_EXISTING, 0, NULL); CHECK(holder != INVALID_HANDLE_VALUE); }
static bool there_by_utf8(const char *path) { wchar_t right[1200]; return rr_from_utf8(path, right, 1200) && rr_exists(right); }
#endif
'''


def in_utf8(common: str) -> str:
    """COMMON for a program whose manifest asks for the UTF-8 code page: its fopen, and the search of a misspelled save."""
    include = '#include "save_misspelled.h"\n'
    opened = '''#ifdef _WIN32
static FILE *fopen_utf8(const char *path, const char *mode) { wchar_t p[1200], m[8]; return rr_from_utf8(path, p, 1200) && rr_from_utf8(mode, m, 8) ? _wfopen(p, m) : NULL; }
#define fopen fopen_utf8
#endif
'''
    return common.replace(include, opened + '#define GetACP() CP_UTF8\n' + include + '#undef GetACP\n') + MISSPELLED


# How often the player is to be told: once at the start, once more for each save refused since.
TOLD = '#define CHECK_TOLD(n) CHECK({} == (n))\n'


class HeldSaveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from retrorecomp.core import toolchain
            cls.cmake, cls.generator = toolchain()
        except Exception as error:      # no compiler in this installation
            raise unittest.SkipTest(f'no C toolchain: {error}')

    def check(self, source: str, *, files=(), folders=(), headers=None):
        from retrorecomp.platforms import build_executable, cmake_target_args
        with tempfile.TemporaryDirectory(prefix='rr-held-') as folder:
            root = Path(folder)
            for name, text in {'harness.c': source, **(headers or {})}.items():
                (root / name).write_text(text, encoding='utf-8')
            listed = ' '.join(f'"{(NATIVE / name).as_posix()}"' for name in ('platform_io.c', 'save_set_aside.c', *files))
            include = ' '.join(f'"{(NATIVE / name).as_posix()}"' for name in ('.', *folders)) + ' "${CMAKE_CURRENT_SOURCE_DIR}"'
            (root / 'CMakeLists.txt').write_text(
                'cmake_minimum_required(VERSION 3.20)\nproject(HeldSave LANGUAGES C)\nset(CMAKE_C_STANDARD 11)\n'
                f'add_executable(held harness.c {listed})\ntarget_include_directories(held PRIVATE {include})\n', encoding='utf-8')
            for command in ([str(self.cmake), '-S', folder, '-B', f'{folder}/build', '-G', self.generator, *cmake_target_args()],
                            [str(self.cmake), '--build', f'{folder}/build', '--config', 'Release']):
                built = subprocess.run(command, capture_output=True, text=True, errors='replace')
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            (root / 'saves').mkdir()
            run = subprocess.run([str(build_executable(root / 'build', 'held')), (root / 'saves').as_posix()], capture_output=True, text=True, timeout=120)
            if 'SKIP' in run.stdout:
                self.skipTest('this account reads every file')
            self.assertEqual((run.returncode, run.stdout.strip()), (0, 'PASSED'), run.stderr)

    def test_the_atari_st(self):
        self.check(COMMON + WRITES + AGAIN + ATARIST + TOLD.format('writes_hold.refused') + functions('atarist_machine/atarist_player.c', 'open_utf8', 'read_file', 'writes_restore',
                                                             'writes_load', 'writes_save', 'writes_tick') + WRITES_MAIN)

    def test_the_commodore_64(self):
        self.check(COMMON + WRITES + NOT_WRITTEN + C64 + TOLD.format('writes_hold.refused') + functions('c64_machine/c64_player.c', 'open_utf8', 'read_file', 'write_file', 'writes_restore',
                                                         'writes_load', 'writes_tick') + WRITES_MAIN)

    def test_the_end_of_a_match_keeps_the_bak_until_the_new_save_is_in_place(self):
        commits = {
            'the Atari ST': WRITES + ATARIST + 'static unsigned rr_st_writes_count(void *s) { (void)s; return 1; }\n' + ONE_FILE_END + '#define COMMIT s_session_save_commit()\n'
            + functions('atarist_machine/atarist_player.c', 'open_utf8') + functions('hostkit/adapters/rrhk_atarist.inc', 's_writes_refused', 's_session_save_commit'),
            'the Commodore 64': WRITES + C64 + 'static unsigned rr_c64_writes_count(void *s) { (void)s; return 1; }\n' + ONE_FILE_END + '#define COMMIT c_session_save_commit()\n'
            + functions('c64_machine/c64_player.c', 'open_utf8', 'write_file') + functions('hostkit/adapters/rrhk_c64.inc', 'c_writes_refused', 'c_session_save_commit'),
            'the X68000': X68_END + functions('hostkit/adapters/rrhk_x68k.inc', 'x_file_equals', 'x_write_back', 'x_session_save_commit'),
            'the PlayStation': PSX_END + functions('psx_machine/psx_main.c', 'make_game_folders', 'file_replace', 'card_write', 'rr_psx_host_card_commit')}
        for machine, source in commits.items():
            with self.subTest(machine=machine):
                self.check(COMMON + source + END_MAIN)

    def test_the_card_of_the_playstation(self):
        main = (NATIVE / 'psx_machine/psx_main.c').read_text(encoding='utf-8')
        state = main[main.index('static RrSaveHold card_hold;'):main.index('RrPsxSession *rr_psx_host_session(')]
        self.check(COMMON + PSX_CARD + state + functions('psx_machine/psx_main.c', 'card_take', 'card_sync', 'make_game_folders', 'file_replace', 'card_write') + PSX_CARD_MAIN)
        adapter = (NATIVE / 'hostkit/adapters/rrhk_psx.c').read_text(encoding='utf-8')
        self.assertIn('.save_notice = rr_psx_card_notice,', adapter)       # 1, 3 and 5 are the kit's RRHK_SAVE_ASIDE, RRHK_SAVE_IN_USE and RRHK_SAVE_FAILED

    def test_a_save_set_aside_is_said_and_no_hint_takes_its_place(self):
        kit = (functions('hostkit/adapters/rrhk_save_held.inc', 'rrc_save_held_notice', 'rrc_save_aside_notice', 'rrc_save_state_notice') + functions('hostkit/adapters/rrhk_start_hint.inc', 'rrc_start_hint')
               + functions('hostkit/shell/rrhk_resume.inc', 'resume_save_notice'))
        machines = {
            'the Atari ST': """
enum { RR_ST_SAVE_DISK = 255 };
static unsigned rr_st_disk_count(void *s) { (void)s; return (unsigned)disks; }
static int rr_st_disk_index(void *s) { (void)s; return 0; }
static int rr_st_insert_disk(void *s, unsigned n) { (void)s; (void)n; return 0; }
static const char *rrhk_tr(const char *english, const char *french) { (void)french; return english; }
static void player_notice(const char *text) { rrhk_notice(text, 3500); }
""" + functions('hostkit/adapters/rrhk_atarist.inc', 's_disks', 's_save_notice') + '#define FRAME s_disks\n#define NOTICE s_save_notice\n#define HINT "Ctrl+Alt+Page Down  Next disk"\n',
            'the Commodore 64': """
static bool rr_c64_starting(void *s) { (void)s; return starting; }
static unsigned rr_c64_disk_count(void *s) { (void)s; return (unsigned)disks; }
static bool rr_c64_drive_turning(void *s) { (void)s; return false; }
static bool player_host_fkey(int key, int mod) { (void)key; (void)mod; return true; }
""" + functions('hostkit/adapters/rrhk_c64.inc', 'c_loading_notice', 'c_save_notice') + '#define FRAME c_loading_notice\n#define NOTICE c_save_notice\n#define HINT "Ctrl+Alt+Page Down  Next disk or side"\n'}
        for machine, source in machines.items():
            with self.subTest(machine=machine):
                self.check(COMMON + FIRST_FRAMES + kit + source + FIRST_FRAMES_MAIN)
        main = (NATIVE / 'hostkit/shell/rrhk_main.c').read_text(encoding='utf-8')
        self.assertLess(main.index('resume_save_notice(m);'), main.index('->run_frame('))

    def test_a_name_already_taken_is_never_replaced(self):
        """The name for a file set aside is free when nothing has it, not when what has it cannot be opened."""
        self.check(COMMON + r'''
int main(int argc, char **argv) {
   char file[1100], aside[2][1200];
   wchar_t wide[1100];
   if (argc < 2) return 2;
   snprintf(file, sizeof file, "%s/save.bin", argv[1]);
   for (int n = 0; n < 2; n++) snprintf(aside[n], 1200, "%s.unusable-%d", file, n + 1);
   if (!can_hold(file)) { printf("SKIP\n"); return 0; }
   rr_from_utf8(file, wide, 1100);
   put(aside[0], "first"); put(file, "second");
   hold(aside[0]);
   CHECK(rr_save_set_aside(wide));
   let_go(aside[0]);
   CHECK(holds(aside[0], "first") && holds(aside[1], "second") && !there(file));
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
''')
        cartridges = functions('cart_save.c', 'set_aside').replace('set_aside(', 'rr_save_set_aside(')
        shared = (NATIVE / 'save_set_aside.c').read_text(encoding='utf-8')
        self.assertEqual(cartridges.strip().removeprefix('static '), shared[shared.index('bool rr_save_set_aside('):].strip())      # one rule, two copies

    @unittest.skipUnless(os.name == 'nt', "Windows' own answers for a share or a drive that is gone")
    def test_a_place_that_is_gone_is_not_a_game_that_never_saved(self):
        """The C runtime says « no such file » for a server, a share or a drive that does not answer, as for a data folder that no save has made yet."""
        self.check(COMMON + functions('x68000_machine/base74/fileio.c', 'open_utf8', 'open_sram') + r'''
static RrSaveFound found(const wchar_t *path, unsigned *tries) { uint8_t *data; size_t size; const RrSaveFound answer = rr_save_read(path, 64, tries, &data, &size); free(data); return answer; }
static int take(const uint8_t *data, size_t size) { (void)data; (void)size; return 0; }
int main(int argc, char **argv) {
   wchar_t folder[1100], path[1200];
   char utf8[1200];
   if (argc < 2) return 2;
   rr_from_utf8(argv[1], folder, 1100);
   const ULONGLONG since = GetTickCount64();
   unsigned tries = RR_SAVE_TRIES;
   /* a first start: no file, then no data folder, by a whole path, with either separator, from the folder in use and from the drive's root */
   const wchar_t *const never[] = {L"%ls\\save.bin", L"%ls\\datas\\saves\\save.bin", L"%ls/datas/saves/save.bin", L"%ls\\\\datas\\\\save.bin", L"datas\\saves\\save.bin", L"\\no such folder\\saves\\save.bin"};
   for (int n = 0; n < 6; n++) { swprintf(path, 1200, never[n], folder); CHECK(found(path, &tries) == RR_SAVE_NONE); }
   CHECK(rr_exists(folder) && tries == RR_SAVE_TRIES);
   /* a share and a drive that are not there: held, at once, and nothing is written when a match ends */
   wchar_t gone[4][64] = {L"\\\\localhost\\no such share\\save.bin", L"\\\\localhost\\no such share\\datas\\saves\\save.bin", L"Z:\\save.bin", L"Z:\\datas\\saves\\save.bin"};
   while (gone[2][0] > L'D' && GetLogicalDrives() >> (gone[2][0] - L'A') & 1) gone[3][0] = --gone[2][0];
   for (int n = 0; n < 4; n++) {
      FILE *file = NULL;
      RrSaveHold hold = {0};
      tries = RR_SAVE_TRIES;
      CHECK(found(gone[n], &tries) == RR_SAVE_HELD && tries == 1);
      CHECK(rr_save_take(&hold, gone[n], 64, take) == RR_SAVE_HELD && hold.held && hold.refused == 1 && !hold.aside);
      tries = RR_SAVE_TRIES;
      CHECK(rr_to_utf8(gone[n], utf8, sizeof utf8) && rr_save_open_by(open_sram, utf8, &tries, &file) == RR_SAVE_HELD && !file);
      CHECK(!rr_save_write_kept(gone[n], "new", 3, &tries));
   }
   CHECK(GetTickCount64() - since < 20000);
   printf("%s\n", failures ? "FAILED" : "PASSED");
   return failures != 0;
}
''')

    def test_what_a_neo_geo_says_when_it_closes(self):
        self.check(COMMON + NEOGEO_CLOSE + functions('neogeo_main.c', 'close_save', 'tell_failure') + NEOGEO_CLOSE_MAIN)
        main = (NATIVE / 'neogeo_main.c').read_text(encoding='utf-8')
        self.assertEqual((main.count('    close_save();\n'), main.count('    tell_failure(result,argc);\n')), (1, 2))        # Windows and Linux
        self.assertEqual((main.count('rr_ng_persist_close()'), main.count('Unable to start this Neo Geo game')), (1, 1))

    def test_the_msx(self):
        self.check(COMMON + MSX + TOLD.format('copies.refused') + functions('msx_machine/msx_player.c', 'disks_load_copies', 'disks_write', 'disks_save') + MSX_MAIN)

    def test_the_cartridges_the_consoles_memories_and_the_arcade_boards(self):
        self.check(COMMON + CART, files=('cart_save.c',), headers={
            'retro16_state_config.h': f'#pragma once\n#define RR16_STATE_NAME "Authored"\n#define RR16_STATE_ROM "{"ab" * 32}"\n'})

    @unittest.skipUnless(os.name == 'nt', "Windows' network paths")
    def test_a_game_on_a_network_share_keeps_its_save(self):
        self.check(COMMON + SHARE, files=('cart_save.c',), headers={
            'retro16_state_config.h': f'#pragma once\n#define RR16_STATE_NAME "Authored"\n#define RR16_STATE_ROM "{"ab" * 32}"\n'})

    def test_the_neo_geo(self):
        self.check(COMMON + NEOGEO + BOARD, files=('neogeo_persistence.c',), headers={
            'geo.h': '#pragma once\n#include <stdint.h>\nstruct Boards { uint8_t nvram[65536], memcard[2048]; };\nextern struct Boards ngsys;\n',
            'retro16_state_config.h': f'#pragma once\n#define RR16_STATE_ROM "{"ab" * 32}"\n'})

    def test_the_msx_at_a_matchs_end(self):
        player = (NATIVE / 'msx_machine/msx_player.c').read_text(encoding='utf-8')
        snapshot = (NATIVE / 'msx_machine/msx_snapshot.inc').read_text(encoding='utf-8')
        disks = 'static bool rrhk_session_active(void) { return true; }\n' + player[player.index('static RrDiskCopies copies;'):player.index('static void disks_at_exit(')]
        after_put = snapshot.split('static bool msx_session_save_put(')[1].split('\n}\n', 1)[1]
        commit = after_put[:after_put.index('/* `--snap-probe')]
        self.check(COMMON + MSX_HEAD + disks + commit + MSX_END, files=('cart_save.c', 'msx_machine/msx_sram.c'), folders=('msx_machine',), headers={
            'retro16_state_config.h': f'#pragma once\n#define RR16_STATE_NAME "game"\n#define RR16_STATE_ROM "{"ab" * 32}"\n'})

    def test_the_cps_boards(self):
        self.check(COMMON + CPS + BOARD, files=('cps1_persistence.c', 'cps1_eeprom.c'), headers={
            'retro16_state_config.h': f'#pragma once\n#define RR16_STATE_ROM "{"ab" * 32}"\n'})

    def test_the_sram_of_the_x68000(self):
        for source in (X68, X68.replace('make(sram, \'h\', 100);\n   look_at(sram);', 'hold(sram);').replace("CHECK(of(sram, 'h', 100));", "CHECK(of(sram, 'n', SRAM));")):
            self.check(COMMON + TOLD.format('rr_x68k_sram_held()') + source, files=('x68000_machine/base74/fileio.c', 'x68000_machine/state/rr_state.c'),
                   folders=('x68000_machine/state',))


if __name__ == '__main__':
    unittest.main()
