/* Checks of the copies of written disks (native/disk_copies.inc), on disks made here: MIT, Retro-Recomp. Built by
 * tools/disk_copies_selftest.py, never into a game. No ROM, no disk image of any game.
 *
 *   disk_copies_checks FOLDER     (an ASCII folder that exists; the checks write their files there)
 *
 * Prints one line per check and a last JSON line {"passed": N, "failed": M}. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#ifdef _WIN32
#include <direct.h>
#define make_folder(path) _mkdir(path)
#define remove_folder(path) _rmdir(path)
#else
#include <sys/stat.h>
#include <unistd.h>
#define make_folder(path) mkdir(path, 0700)
#define remove_folder(path) rmdir(path)
#endif
#include "disk_copies.inc"

static int passed, failed;
static void expect(const char *name, int condition)
{
    printf("%s %s\n", condition ? "ok  " : "FAIL", name);
    if (condition) ++passed; else ++failed;
}

static char root[900];
static uint8_t disk_a[2048], disk_b[4096], embedded_a[2048], embedded_b[4096];

static void file_path(char *out, size_t size, const char *folder, const char *name) { snprintf(out, size, "%s/%s/%s", root, folder, name); }

static long read_file(const char *folder, const char *name, uint8_t *into, size_t room)
{
    char path[1100];
    file_path(path, sizeof path, folder, name);
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    long n = (long)fread(into, 1, room, f);
    fclose(f);
    return n;
}

static void write_file(const char *folder, const char *name, const uint8_t *data, size_t size)
{
    char path[1100];
    file_path(path, sizeof path, folder, name);
    FILE *f = fopen(path, "wb");
    if (f) { fwrite(data, 1, size, f); fclose(f); }
}

static int exists(const char *folder, const char *name)
{
    char path[1100];
    file_path(path, sizeof path, folder, name);
    FILE *f = fopen(path, "rb");
    if (f) fclose(f);
    return f != NULL;
}

static void fresh(RrDiskCopies *c, const char *folder)
{
    char path[1100];
    snprintf(path, sizeof path, "%s/%s", root, folder);
    make_folder(path);
    for (size_t i = 0; i < sizeof embedded_a; ++i) embedded_a[i] = (uint8_t)(i * 7);
    for (size_t i = 0; i < sizeof embedded_b; ++i) embedded_b[i] = (uint8_t)(i * 13 + 1);
    memcpy(disk_a, embedded_a, sizeof disk_a);
    memcpy(disk_b, embedded_b, sizeof disk_b);
    memset(c, 0, sizeof *c);
    rr_disk_copies_init(c, path);
    c->disk[0] = (RrDiskImage){ disk_a, sizeof disk_a, 0, 0 };
    c->disk[1] = (RrDiskImage){ disk_b, sizeof disk_b, 0, 0 };
    c->count = 2;
}

int main(int argc, char **argv)
{
    if (argc < 2 || strlen(argv[1]) >= sizeof root) { fprintf(stderr, "usage: disk_copies_checks FOLDER\n"); return 2; }
    strcpy(root, argv[1]);
    static uint8_t read_back[8192];
    RrDiskCopies c;

    /* The start: no copy, a copy of the right size, a copy of another size (set aside whole, and the game saves again). */
    fresh(&c, "start");
    expect("no copy: the embedded disks stay", rr_disk_copies_load(&c) == 0 && !memcmp(disk_a, embedded_a, sizeof disk_a));
    uint8_t other[2048];
    memset(other, 0x3C, sizeof other);
    write_file("start", "disk-1.dsk", other, sizeof other);
    write_file("start", "disk-2.dsk", other, sizeof other);                   /* disk 2 is 4096 bytes: not its copy */
    expect("a copy of the disk's size replaces it in memory, one of another size does not",
           rr_disk_copies_load(&c) == 1 && !memcmp(disk_a, other, sizeof disk_a) && !memcmp(disk_b, embedded_b, sizeof disk_b));
    expect("the copy of another size is set aside whole, the player told", !exists("start", "disk-2.dsk") && c.aside && !c.refused && !c.disk[1].held
           && read_file("start", "disk-2.dsk.unusable-1", read_back, sizeof read_back) == (long)sizeof other && !memcmp(read_back, other, sizeof other));
    write_file("start", "disk-1.dsk", other, sizeof other - 1);
    memcpy(disk_a, embedded_a, sizeof disk_a);
    c.aside = 0;
    expect("a copy one byte short is not the disk's", rr_disk_copies_load(&c) == 0 && !memcmp(disk_a, embedded_a, sizeof disk_a) && c.aside);
    disk_a[1] = 0x44;
    rr_disk_copies_written(&c, 0);
    expect("the next write makes a new copy and leaves the short one aside", rr_disk_copies_save(&c)
           && read_file("start", "disk-1.dsk", read_back, sizeof read_back) == (long)sizeof disk_a && read_back[1] == 0x44
           && read_file("start", "disk-1.dsk.unusable-1", read_back, sizeof read_back) == (long)sizeof other - 1);
    fresh(&c, "start");
    expect("a sound copy sets nothing aside", rr_disk_copies_load(&c) == 1 && !c.aside);
    rr_disk_copy_refused(&c, 0);                                              /* the machine cannot use it for another reason */
    expect("a copy its machine refuses is set aside too", c.aside && !exists("start", "disk-1.dsk") && exists("start", "disk-1.dsk.unusable-2"));
#ifdef _WIN32
    /* half of a copy, that another program is still writing there: it cannot be moved, so it is held */
    char half[1100];
    fresh(&c, "start");
    write_file("start", "disk-1.dsk", other, 100);
    file_path(half, sizeof half, "start", "disk-1.dsk");
    HANDLE copying = CreateFileA(half, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    const unsigned halves = rr_disk_copies_load(&c);
    CloseHandle(copying);
    disk_a[1] = 0x45;
    rr_disk_copies_written(&c, 0);
    expect("a copy that cannot be set aside is held", !halves && !c.aside && c.refused == 1 && c.disk[0].held && rr_disk_copies_save(&c)
           && read_file("start", "disk-1.dsk", read_back, sizeof read_back) == 100);
#endif

    /* The timed write: nothing before the disks have been quiet long enough, then the marked disk only. */
    fresh(&c, "timed");
    disk_b[100] = 0xEE;
    rr_disk_copies_written(&c, 1);
    rr_disk_copies_frame(&c, 1, 1);
    for (int f = 1; f < RR_DISK_COPY_QUIET; ++f) rr_disk_copies_frame(&c, 0, 1);
    expect("not written before the disks are quiet", !exists("timed", "disk-2.dsk") && c.disk[1].dirty);
    rr_disk_copies_frame(&c, 0, 1);
    expect("written once they are quiet, the marked disk only",
           read_file("timed", "disk-2.dsk", read_back, sizeof read_back) == (long)sizeof disk_b
           && !memcmp(read_back, disk_b, sizeof disk_b) && !exists("timed", "disk-1.dsk") && !c.disk[1].dirty
           && !exists("timed", "disk-2.dsk.tmp"));
    disk_b[101] = 0xDD;
    rr_disk_copies_written(&c, 1);
    for (int f = 0; f < RR_DISK_COPY_QUIET + 5; ++f) rr_disk_copies_frame(&c, 0, 0);
    expect("a frame that may not write keeps the disk due", c.disk[1].dirty && read_file("timed", "disk-2.dsk", read_back,
           sizeof read_back) == (long)sizeof disk_b && read_back[101] != 0xDD);
    rr_disk_copies_frame(&c, 0, 1);
    expect("and the next frame that may writes it", !c.disk[1].dirty && read_file("timed", "disk-2.dsk", read_back,
           sizeof read_back) == (long)sizeof disk_b && read_back[101] == 0xDD);

    /* A write that fails leaves the old copy whole and the disk marked. */
    char blocked[1100];
    snprintf(blocked, sizeof blocked, "%s/timed/disk-2.dsk.tmp", root);
    make_folder(blocked);                                                     /* the staged file cannot be opened */
    disk_b[102] = 0xCC;
    rr_disk_copies_written(&c, 1);
    expect("a failed write leaves the disk marked", !c.failed && !rr_disk_copies_save(&c) && c.disk[1].dirty);
    expect("and is to be told", c.failed);
    expect("and the old copy whole", read_file("timed", "disk-2.dsk", read_back, sizeof read_back) == (long)sizeof disk_b
           && read_back[101] == 0xDD && read_back[102] != 0xCC);
    remove_folder(blocked);
    expect("tried again, it is written", rr_disk_copies_save(&c) && !c.failed && !c.disk[1].dirty
           && read_file("timed", "disk-2.dsk", read_back, sizeof read_back) == (long)sizeof disk_b && read_back[102] == 0xCC);

    /* In play, a write that fails is not tried again at the next frame, which would hold the game back: as many frames later. */
    make_folder(blocked);
    disk_b[103] = 0xBB;
    rr_disk_copies_written(&c, 1);
    rr_disk_copies_frame(&c, 1, 1);
    for (int f = 0; f < RR_DISK_COPY_QUIET; ++f) rr_disk_copies_frame(&c, 0, 1);
    expect("the write failed in play", c.failed && c.disk[1].dirty);
    remove_folder(blocked);
    for (int f = 1; f < RR_DISK_COPY_QUIET; ++f) rr_disk_copies_frame(&c, 0, 1);
    expect("no other try for as many frames", c.failed && c.disk[1].dirty);
    rr_disk_copies_frame(&c, 0, 1);
    expect("then it is written", !c.failed && !c.disk[1].dirty && read_file("timed", "disk-2.dsk", read_back, sizeof read_back) == (long)sizeof disk_b && read_back[103] == 0xBB);

    /* The clean end of a match: the previous copy kept as .bak, then the match's disk. */
    fresh(&c, "commit");
    write_file("commit", "disk-1.dsk", other, sizeof other);
    disk_a[5] = 0x99;
    rr_disk_copies_written(&c, 0);
    disk_b[6] = 0x88;
    rr_disk_copies_written(&c, 1);                                            /* disk 2 has no copy yet: no .bak to keep */
    expect("the commit writes every marked disk", rr_disk_copies_commit(&c) && !rr_disk_copies_dirty_any(&c));
    expect("the previous copy kept as .bak", read_file("commit", "disk-1.dsk.bak", read_back, sizeof read_back) == (long)sizeof other
           && !memcmp(read_back, other, sizeof other));
    char temporary[64];
    snprintf(temporary, sizeof temporary, "disk-1.dsk.bak.%lu.tmp", (unsigned long)rr_process_id());
    expect("the match's disks written", read_file("commit", "disk-1.dsk", read_back, sizeof read_back) == (long)sizeof disk_a
           && read_back[5] == 0x99 && read_file("commit", "disk-2.dsk", read_back, sizeof read_back) == (long)sizeof disk_b
           && read_back[6] == 0x88 && !exists("commit", "disk-2.dsk.bak") && !exists("commit", temporary));
    snprintf(blocked, sizeof blocked, "%s/commit/disk-1.dsk.bak.%lu.tmp", root, (unsigned long)rr_process_id());
    make_folder(blocked);                                                     /* the .bak cannot be staged */
    disk_a[7] = 0x77;
    rr_disk_copies_written(&c, 0);
    expect("no .bak: the copy is not rewritten and the commit says so", !rr_disk_copies_commit(&c) && !c.disk[0].dirty
           && read_file("commit", "disk-1.dsk", read_back, sizeof read_back) == (long)sizeof disk_a && read_back[7] != 0x77);
    remove_folder(blocked);
    /* A .bak that nothing can replace (a folder in its place), match after match: the disks are written, one copy of the last one waits beside it. */
    char in_the_way[1100], folder_file[1200];
    file_path(in_the_way, sizeof in_the_way, "commit", "disk-1.dsk.bak");
    remove(in_the_way);
    make_folder(in_the_way);
    snprintf(folder_file, sizeof folder_file, "%s/x", in_the_way);
    FILE *kept_there = fopen(folder_file, "wb");
    if (kept_there) fclose(kept_there);
    for (uint8_t match = 1; match <= 2; ++match) {
        disk_a[7] = match;
        rr_disk_copies_written(&c, 0);
        expect("a .bak that cannot be replaced: the match's disk is written, one leftover under one name", rr_disk_copies_commit(&c)
               && read_file("commit", "disk-1.dsk", read_back, sizeof read_back) == (long)sizeof disk_a && read_back[7] == match
               && !exists("commit", temporary) && read_file("commit", "disk-1.dsk.bak.tmp", read_back, sizeof read_back) == (long)sizeof disk_a
               && (match == 1 || read_back[7] == 1));
    }
    remove(folder_file);
    remove_folder(in_the_way);
    disk_a[7] = 3;
    rr_disk_copies_written(&c, 0);
    expect("and none once the .bak is free again", rr_disk_copies_commit(&c) && !exists("commit", "disk-1.dsk.bak.tmp") && !exists("commit", temporary)
           && read_file("commit", "disk-1.dsk.bak", read_back, sizeof read_back) == (long)sizeof disk_a && read_back[7] == 2);

    /* A copy that another program holds at the start: the embedded disk plays and the copy is never written, not even once it is free. */
    fresh(&c, "held");
    write_file("held", "disk-1.dsk", other, sizeof other);
    char held[1100];
    file_path(held, sizeof held, "held", "disk-1.dsk");
#ifdef _WIN32
    HANDLE holder = CreateFileA(held, GENERIC_READ, 0, NULL, OPEN_EXISTING, 0, NULL);
#else
    chmod(held, 0);                                                           /* no such lock there: it cannot be read */
#endif
    const int kept_out = !exists("held", "disk-1.dsk");                       /* (root reads everything on Linux) */
    if (kept_out) expect("a held copy is not « no copy »", rr_disk_copies_load(&c) == 0 && c.disk[0].held && !c.disk[1].held && c.refused == 1
                         && !memcmp(disk_a, embedded_a, sizeof disk_a));
#ifdef _WIN32
    CloseHandle(holder);
#else
    chmod(held, 0600);
#endif
    if (kept_out) {
        disk_a[8] = 0x66;
        rr_disk_copies_written(&c, 0);
        rr_disk_copies_written(&c, 1);
        expect("the other disk is saved, the held copy is left alone and the player told again", rr_disk_copies_save(&c) && c.refused == 2
               && exists("held", "disk-2.dsk") && read_file("held", "disk-1.dsk", read_back, sizeof read_back) == (long)sizeof other
               && !memcmp(read_back, other, sizeof other));
        rr_disk_copies_written(&c, 0);
        expect("nor does the end of a match write it, and it says so", !rr_disk_copies_commit(&c) && !c.disk[0].dirty
               && read_file("held", "disk-1.dsk", read_back, sizeof read_back) == (long)sizeof other && !memcmp(read_back, other, sizeof other)
               && !exists("held", "disk-1.dsk.bak"));
    }

    /* Six copies that cannot be read (a folder in the place of each) wait two seconds together, not two each. */
    fresh(&c, "many");
    c.count = 6;
    for (unsigned n = 0; n < c.count; ++n) {
        c.disk[n] = (RrDiskImage){ disk_a, sizeof disk_a, 0, 0 };
        wchar_t folder[1100];
        if (rr_disk_copy_path(&c, n, folder, 1100)) rr_mkdir(folder);
    }
    const time_t from = time(NULL);
    expect("every held copy is told", rr_disk_copies_load(&c) == 0 && c.refused == 6 && c.disk[0].held && c.disk[5].held);
    expect("the held copies share the tries", time(NULL) - from < 9);      /* two seconds, twelve before */

    /* A run without copies (headless) reads and writes nothing. */
    RrDiskCopies none;
    memset(&none, 0, sizeof none);
    rr_disk_copies_init(&none, NULL);
    none.disk[0] = (RrDiskImage){ disk_a, sizeof disk_a, 0, 0 };
    none.count = 1;
    rr_disk_copies_written(&none, 0);
    expect("no copies folder: nothing read, nothing written", rr_disk_copies_load(&none) == 0 && rr_disk_copies_save(&none)
           && rr_disk_copies_commit(&none) && !none.disk[0].dirty);
    char long_name[1200];
    memset(long_name, 'x', sizeof long_name - 1);
    long_name[sizeof long_name - 1] = 0;
    expect("a folder name too long is refused", !rr_disk_copies_init(&none, long_name) && !rr_disk_copies_enabled(&none));

    printf("{\"passed\": %d, \"failed\": %d}\n", passed, failed);
    return 0;                                    /* the JSON line carries the verdict */
}
