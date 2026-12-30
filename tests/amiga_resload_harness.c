/* ROM-free checks of native/amiga_whdload/rr_resload.c on a flat 16 MiB guest memory with authored files.
   Prints one line per failed check and exits with the number of failures (0: all passed). */
#include "rr_resload.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned char mem[1 << 24];
static int failures, flushes;
static char saved_name[64];
static uint32_t saved_offset, saved_size;
static unsigned char saved_bytes[64];
static int saved_whole;

#define CHECK(cond) do { if (!(cond)) { printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #cond); failures++; } } while (0)

static uint8_t rd(void *u, uint32_t a) { (void)u; return mem[a & 0xFFFFFF]; }
static void wr(void *u, uint32_t a, uint8_t v) { (void)u; mem[a & 0xFFFFFF] = v; }
static void put16(uint32_t a, uint16_t v) { mem[a] = (uint8_t)(v >> 8); mem[a + 1] = (uint8_t)v; }
static void put32(uint32_t a, uint32_t v) { put16(a, (uint16_t)(v >> 16)); put16(a + 2, (uint16_t)v); }
static uint16_t get16(uint32_t a) { return (uint16_t)(mem[a] << 8 | mem[a + 1]); }
static uint32_t get32(uint32_t a) { return (uint32_t)get16(a) << 16 | get16(a + 2); }
static void puts_at(uint32_t a, const char *s) { memcpy(mem + a, s, strlen(s) + 1); }

static const unsigned char file_main[] = "main program bytes";
static unsigned char disk1[4096];

/* An RNC1 file and its unpacked bytes, written by tests/test_amiga_resload.py with its own encoder. */
static unsigned char *packed_file, *expected_file;
static uint32_t packed_size, expected_size;

/* The authored install: what the host lists, in a scrambled order on purpose (the layer sorts). "packed" is only
   looked up by name. Sizes are the sizes the files report. */
typedef struct Listed { const char *name; uint32_t size; } Listed;
static const Listed listed[] = {
    {"saves/Slot3", 300}, {"main", 18}, {"levels/L2.dat", 20}, {"Disk.1", 4096}, {"saves/slot1", 100},
    {"levels/deep/x.dat", 5}, {"saves/SLOT2", 200}, {"levels/l1.dat", 10}, {"levels/Deep/y.dat", 6}
};

static int list_files_cb(void *u, uint32_t index, const char **name, uint32_t *size) {
    (void)u;
    if (index >= sizeof listed / sizeof listed[0]) return 0;
    *name = listed[index].name;
    *size = listed[index].size;
    return 1;
}

/* An install whose archive has empty folders: listed as names that end in '/', which are no files. */
static int list_with_folders(void *u, uint32_t index, const char **name, uint32_t *size) {
    static const char *names[] = {"highs/Pinball/", "main", "Save/"};
    (void)u;
    if (index >= sizeof names / sizeof names[0]) return 0;
    *name = names[index];
    *size = index == 1 ? 18 : 0;
    return 1;
}

/* The player's authored "Kickstart": 512 bytes of pattern, and a log of what the layer asked for. */
static unsigned char fake_kick[512];
static uint16_t fake_kick_crc;
static char kick_log[256];
static int kick_calls;

static int kickstart_cb(void *u, uint32_t size, uint16_t crc16, const char *name, uint32_t destination) {
    (void)u;
    kick_calls++;
    if (strlen(kick_log) + strlen(name) + 2 < sizeof kick_log) { strcat(kick_log, name); strcat(kick_log, ","); }
    if (size != sizeof fake_kick || crc16 != fake_kick_crc) return 0;
    memcpy(mem + destination, fake_kick, sizeof fake_kick);
    return 1;
}

static int lookup(void *u, const char *name, const uint8_t **data, uint32_t *size) {
    (void)u;
    if (!strcmp(name, "Save/")) { *data = NULL; *size = 0; return 1; }       /* as a session's list answers it */
    if (!strcmp(name, "main")) { *data = file_main; *size = sizeof file_main - 1; return 1; }
    if (!strcmp(name, "packed") && packed_file) { *data = packed_file; *size = packed_size; return 1; }
    if (!strcmp(name, "Disk.1")) { *data = disk1; *size = sizeof disk1; return 1; }
    return 0;
}

static int save(void *u, const char *name, uint32_t offset, const uint8_t *data, uint32_t size, int whole) {
    (void)u;
    snprintf(saved_name, sizeof saved_name, "%s", name);
    saved_offset = offset; saved_size = size; saved_whole = whole;
    memcpy(saved_bytes, data, size < sizeof saved_bytes ? size : sizeof saved_bytes);
    return 0;
}

static void on_flush(void *u) { (void)u; flushes++; }

static RrResload make(uint16_t version, uint16_t flags) {
    RrResloadHost host = {NULL, rd, wr, lookup, save, NULL, on_flush, list_files_cb, kickstart_cb, NULL};
    RrResload r;
    rr_resload_init(&r, &host, 0x100000, version, flags);
    return r;
}

static void files_and_disks(void) {
    RrResload r = make(17, 0);
    uint32_t regs[16] = {0};
    puts_at(0x2000, "main");
    regs[8] = 0x2000; regs[9] = 0x3000;
    CHECK(rr_resload_call(&r, 0x08, regs) == RR_RESLOAD_RETURN);
    CHECK(regs[0] == sizeof file_main - 1 && regs[1] == 0 && !memcmp(mem + 0x3000, file_main, regs[0]));
    CHECK(flushes == 1);
    regs[8] = 0x2000;
    CHECK(rr_resload_call(&r, 0x24, regs) == RR_RESLOAD_RETURN && regs[0] == sizeof file_main - 1);
    regs[0] = 4; regs[1] = 5; regs[8] = 0x2000; regs[9] = 0x3100;          /* LoadFileOffset: 4 bytes from 5 */
    CHECK(rr_resload_call(&r, 0x4C, regs) == RR_RESLOAD_RETURN && !memcmp(mem + 0x3100, "prog", 4));
    puts_at(0x2100, "absent");
    regs[8] = 0x2100;
    CHECK(rr_resload_call(&r, 0x08, regs) == RR_RESLOAD_RETURN && regs[0] == 0 && regs[1] == RR_DOS_OBJECT_NOT_FOUND);
    for (unsigned k = 0; k < sizeof disk1; k++) disk1[k] = (unsigned char)(k * 7);
    regs[0] = 512; regs[1] = 16; regs[2] = 1; regs[8] = 0x4000;             /* DiskLoad */
    CHECK(rr_resload_call(&r, 0x28, regs) == RR_RESLOAD_RETURN && regs[0] == 0xFFFFFFFFu && mem[0x4000] == ((512 * 7) & 0xFF));
    regs[0] = 4090; regs[1] = 16; regs[2] = 1; regs[8] = 0x4000;
    CHECK(rr_resload_call(&r, 0x28, regs) == RR_RESLOAD_RETURN && regs[1] == RR_DOS_SEEK_ERROR);
    regs[0] = 0; regs[1] = 16; regs[2] = 2;
    CHECK(rr_resload_call(&r, 0x28, regs) == RR_RESLOAD_RETURN && regs[1] == RR_DOS_OBJECT_NOT_FOUND);
    RrResload strict = make(17, 0x2);                                         /* WHDLF_NoError: failures abort */
    regs[8] = 0x2100;
    CHECK(rr_resload_call(&strict, 0x08, regs) == RR_RESLOAD_ABORT && strstr(strict.message, "absent"));
    puts_at(0x2200, "highs");
    memcpy(mem + 0x5000, "SCORES", 6);
    regs[0] = 6; regs[1] = 10; regs[8] = 0x2200; regs[9] = 0x5000;          /* SaveFileOffset */
    CHECK(rr_resload_call(&r, 0x38, regs) == RR_RESLOAD_RETURN && regs[0] == 0xFFFFFFFFu);
    CHECK(!strcmp(saved_name, "highs") && saved_offset == 10 && saved_size == 6 && !saved_whole && !memcmp(saved_bytes, "SCORES", 6));
    /* WHDLTAG_IOERR_GET: every call but Control sets or resets the DOS error; GetFileSize of a missing file leaves « not found »,
       which tells it from an empty file (Treasure Trap makes its save disk only then). */
    const uint32_t tags = 0x5800;
    put32(tags, 0x8800000Eu); put32(tags + 4, 0xAAAAAAAAu); put32(tags + 8, 0);
    regs[8] = 0x2100;
    CHECK(rr_resload_call(&r, 0x24, regs) == RR_RESLOAD_RETURN && regs[0] == 0);
    regs[8] = tags;
    CHECK(rr_resload_call(&r, 0x34, regs) == RR_RESLOAD_RETURN && get32(tags + 4) == RR_DOS_OBJECT_NOT_FOUND);
    CHECK(rr_resload_call(&r, 0x34, regs) == RR_RESLOAD_RETURN && get32(tags + 4) == RR_DOS_OBJECT_NOT_FOUND);   /* Control keeps it */
    regs[8] = 0x2000;
    CHECK(rr_resload_call(&r, 0x24, regs) == RR_RESLOAD_RETURN && regs[0] == sizeof file_main - 1);
    regs[8] = tags;
    CHECK(rr_resload_call(&r, 0x34, regs) == RR_RESLOAD_RETURN && get32(tags + 4) == 0);
    regs[8] = 0x2100;
    CHECK(rr_resload_call(&r, 0x08, regs) == RR_RESLOAD_RETURN && r.io_error == RR_DOS_OBJECT_NOT_FOUND);   /* a failed load */
    regs[8] = 0x2000; regs[9] = 0x3000;
    CHECK(rr_resload_call(&r, 0x08, regs) == RR_RESLOAD_RETURN && r.io_error == 0);                         /* then a good one */
}

static void crc_and_control(void) {
    RrResload r = make(17, 0);
    uint32_t regs[16] = {0};
    memcpy(mem + 0x6000, "123456789", 9);
    regs[0] = 9; regs[8] = 0x6000;
    CHECK(rr_resload_call(&r, 0x30, regs) == RR_RESLOAD_RETURN && regs[0] == 0xBB3D);
    r.custom[0] = 3;
    put32(0x6100, 0x88000011u); put32(0x6104, 0);          /* VERSION_GET */
    put32(0x6108, 0x88000007u); put32(0x610C, 0);          /* CUSTOM1_GET */
    put32(0x6110, 1); put32(0x6114, 0);                    /* TAG_IGNORE */
    put32(0x6118, 0x88000001u); put32(0x611C, 0);          /* ECLOCKFREQ_GET */
    put32(0x6120, 0);
    regs[8] = 0x6100;
    CHECK(rr_resload_call(&r, 0x34, regs) == RR_RESLOAD_RETURN && regs[0] == 0xFFFFFFFFu);
    CHECK(get32(0x6104) == RR_RESLOAD_WHDLOAD_VERSION && get32(0x610C) == 3 && get32(0x611C) == 709379u);
    r.scratch = 0x6800; r.time_days = 8035; r.time_mins = 13 * 60 + 7; r.time_ticks = 50 * 9;   /* 2000-01-01 13:07:09 */
    put32(0x6300, 0x88000014u); put32(0x6304, 0); put32(0x6308, 0);     /* TIME_GET */
    regs[8] = 0x6300;
    CHECK(rr_resload_call(&r, 0x34, regs) == RR_RESLOAD_RETURN && get32(0x6304) == 0x6800);
    CHECK(get32(0x6800) == 8035 && mem[0x680C] == 0 && mem[0x680D] == 1 && mem[0x680E] == 1);
    CHECK(mem[0x680F] == 13 && mem[0x6810] == 7 && mem[0x6811] == 9);
    r.time_days = 365 + 31 + 28;                            /* 1979-03-01 */
    CHECK(rr_resload_call(&r, 0x34, regs) == RR_RESLOAD_RETURN && mem[0x680C] == 79 && mem[0x680D] == 3 && mem[0x680E] == 1);
    put32(0x6200, 0x88000003u); put32(0x6208, 0);         /* a private tag: FALSE and noted, as WHDLoad */
    regs[8] = 0x6200;
    CHECK(rr_resload_call(&r, 0x34, regs) == RR_RESLOAD_RETURN && regs[0] == 0 && r.unknown_tags == 1 && strstr(r.message, "0x88000003"));
    /* GetCustom(buflen, reserved, buffer): no Custom/S string, so an empty one; TRUE when it fits (Bloodwych's slave tests it) */
    mem[0x6400] = 'x'; regs[0] = 127; regs[1] = 0; regs[8] = 0x6400;
    CHECK(rr_resload_call(&r, 0x80, regs) == RR_RESLOAD_RETURN && regs[0] == 0xFFFFFFFFu && mem[0x6400] == 0);
    mem[0x6400] = 'x'; regs[0] = 0;                         /* no room even for the zero: FALSE, nothing written */
    CHECK(rr_resload_call(&r, 0x80, regs) == RR_RESLOAD_RETURN && regs[0] == 0 && mem[0x6400] == 'x');
}

/* RNC method 2 and TPWM, both of "abcabcabc" (literals, then a match), authored from the formats; the RNC2 header carries
   the two CRCs its unpacking is checked by. */
static void packed_formats(void) {
    static const unsigned char rnc2_data[] = {0x52,0x4e,0x43,0x02,0,0,0,9,0,0,0,7,0x0f,0xa6,0xb3,0xca,0,1,0x04,0x61,0x62,0x63,0x9e,0x02,0x00};
    static const unsigned char tpwm_data[] = {0x54,0x50,0x57,0x4d,0,0,0,9,0x10,0x61,0x62,0x63,0x03,0x03};
    /* The older RNC1: a 12-byte header without checksums, read backwards. Authored, as the two above. */
    static const unsigned char old_rnc1[] = {0x52,0x4e,0x43,0x01,0x00,0x00,0x00,0x09,0x00,0x00,0x00,0x07,0x00,0x41,0x05,0x61,0x62,0x63,0xdb};
    const unsigned char *sets[3] = {rnc2_data, tpwm_data, old_rnc1};
    const uint32_t sizes[3] = {sizeof rnc2_data, sizeof tpwm_data, sizeof old_rnc1};
    for (int n = 0; n < 3; n++) {
        RrResload r = make(17, 0);
        uint32_t regs[16] = {0};
        memcpy(mem + 0x8000, sets[n], sizes[n]);
        memset(mem + 0x9000, 0, 16);
        regs[8] = 0x8000; regs[9] = 0x9000;
        CHECK(rr_resload_call(&r, 0x18, regs) == RR_RESLOAD_RETURN && regs[0] == 9);
        CHECK(!memcmp(mem + 0x9000, "abcabcabc", 9));
    }
    /* One bit of it changed: its stream no longer ends with its output, the only proof it has. */
    RrResload r = make(17, 0);
    uint32_t regs[16] = {0};
    memcpy(mem + 0x8000, old_rnc1, sizeof old_rnc1);
    mem[0x8000 + sizeof old_rnc1 - 1] ^= 0x20;
    regs[8] = 0x8000; regs[9] = 0x9000;
    CHECK(rr_resload_call(&r, 0x18, regs) == RR_RESLOAD_REFUSED && strstr(r.message, "RNC1"));
}

static void refusals(void) {
    RrResload r = make(17, 0);
    uint32_t regs[16] = {0};
    memcpy(mem + 0x8000, "IMP!", 4);                        /* a format recognised but not unpacked yet */
    regs[8] = 0x8000; regs[9] = 0x9000;
    CHECK(rr_resload_call(&r, 0x18, regs) == RR_RESLOAD_REFUSED && strstr(r.message, "Imploder"));
    memcpy(mem + 0x8000, "DATA", 4);                        /* unpacked data: size 0, as WHDLoad */
    CHECK(rr_resload_call(&r, 0x18, regs) == RR_RESLOAD_RETURN && regs[0] == 0);
    CHECK(rr_resload_call(&r, 0x5C, regs) == RR_RESLOAD_REFUSED && strstr(r.message, "ProtectSMC"));
    CHECK(rr_resload_call(&r, 0x90, regs) == RR_RESLOAD_REFUSED);
    RrResload old = make(4, 0);                             /* Control needs ws_Version 5 */
    CHECK(rr_resload_call(&old, 0x34, regs) == RR_RESLOAD_REFUSED && strstr(old.message, "newer slave"));
    CHECK(r.calls[0x18 / 4] == 2 && r.calls[0x5C / 4] == 1);
    /* Abort(success, primary, secondary) at (a7), as the autodoc's synopsis: TDREASON_DOSREAD, AmigaDOS error 103, a name */
    memcpy(mem + 0x7100, "Game", 5);
    put32(0x7000, 1); put32(0x7000 + 4, 103); put32(0x7000 + 8, 0x7100);
    regs[15] = 0x7000;
    CHECK(rr_resload_call(&r, 0x04, regs) == RR_RESLOAD_ABORT && r.abort_reason[0] == 1 && r.abort_reason[1] == 103 &&
          r.abort_reason[2] == 0x7100);
    CHECK(strstr(r.message, "could not read the file \"Game\"") && strstr(r.message, "not enough memory"));
    /* reached with jsr: the return address above the arguments is skipped */
    put32(0x6FFC, 0x00C50040); regs[15] = 0x6FFC;
    CHECK(rr_resload_call(&r, 0x04, regs) == RR_RESLOAD_ABORT && r.abort_reason[0] == 1 && r.abort_reason[1] == 103);
    /* an unknown reason keeps its numbers */
    put32(0x7000, 99); regs[15] = 0x7000;
    CHECK(rr_resload_call(&r, 0x04, regs) == RR_RESLOAD_ABORT && strstr(r.message, "reason 99"));
}

/* A patch list at 0x10000 (labels are offsets from its start), applied to 0x20000. */
static void patches(void) {
    RrResload r = make(17, 0);
    uint32_t L = 0x10000, D = 0x20000, p = L;
    memset(mem + D, 0xAA, 0x200);
    put32(D + 0x60, 0x00000010);
    put32(D + 0x70, 0x0000FFFF);
#define W(v) (put16(p, (uint16_t)(v)), p += 2)
#define LONG(v) (put32(p, (uint32_t)(v)), p += 4)
#define CMD(c, off) (W(0x8000 | (c)), W(off))
    CMD(1, 0x00);                         /* PL_R */
    CMD(2, 0x02); W(0x100);               /* PL_P  -> L+0x100 */
    CMD(3, 0x08); W(0x104);               /* PL_PS -> L+0x104 */
    CMD(4, 0x0E); W(0x0006);              /* PL_S  bra +8 */
    CMD(5, 0x12);                         /* PL_I */
    CMD(6, 0x14); W(0x0055);              /* PL_B */
    CMD(7, 0x16); W(0x1234);              /* PL_W */
    W(8); LONG(0x18); LONG(0xCAFEBABE);    /* PL_L with a 32-bit address */
    CMD(9, 0x1C); LONG(0x40);             /* PL_A: write D+0x40 */
    CMD(10, 0x20); W(0x108);              /* PL_PA: write L+0x108 */
    CMD(11, 0x24); W(6);                  /* PL_NOP 6 bytes */
    CMD(12, 0x2A); W(3);                  /* PL_C 3 bytes */
    CMD(13, 0x2D);                        /* PL_CB */
    CMD(14, 0x2E);                        /* PL_CW */
    CMD(15, 0x30);                        /* PL_CL */
    CMD(16, 0x34); W(0x10C); W(4);        /* PL_PSS: jsr + 4 bytes of NOP */
    CMD(18, 0x60); W(0x05);               /* PL_AB */
    CMD(19, 0x62); W(0x0001);             /* PL_AW */
    CMD(20, 0x70); LONG(0x00000001);      /* PL_AL */
    CMD(22, 0x74); W(0x0F);               /* PL_ORB */
    CMD(45, 0x76); W(0x00F0);             /* PL_ANDW */
    CMD(21, 0x80); W(3); W(0x4142); W(0x4300);   /* PL_DATA "ABC" (padded) */
    CMD(25, 0x90); W(0x110);              /* PL_GA: store D+0x90 at L+0x110 */
    W(0x4000 | 29);                       /* PL_IFC1 (Custom1 is 0: false) */
    CMD(7, 0xA0); W(0x1111);
    W(0x4000 | 39);                       /* PL_ELSE */
    CMD(7, 0xA0); W(0x2222);
    W(0x4000 | 28);                       /* nested PL_IFBW (false) */
    CMD(7, 0xA2); W(0x3333);
    W(0x4000 | 40);                       /* PL_ENDIF */
    W(0x4000 | 40);                       /* PL_ENDIF */
    W(0x4000 | 47); W(0);                 /* PL_IFC1EQ 0 (true) */
    CMD(7, 0xA4); W(0x4444);
    W(0x4000 | 40);
    CMD(41, 0xA6); W(0x114);              /* PL_VB from L+0x114 */
    CMD(4, 0xB0); W(0);                   /* PL_S  of 2 bytes, then one on the word after it */
    CMD(4, 0xB2); W(0x0008);
    CMD(17, 0); W(0x180);                 /* PL_NEXT -> list at L+0x180 */
    put16(L + 0x114, 0x7700);
    p = L + 0x180;
    CMD(7, 0xA8); W(0x5555);              /* the next list: its labels count from L+0x180 */
    CMD(10, 0xAC); W(0x10);               /* PL_PA -> L+0x190 */
    W(0);                                 /* PL_END */
    CHECK(rr_resload_patch(&r, L, D) == RR_RESLOAD_RETURN);
    CHECK(get16(D) == 0x4E75);
    CHECK(get16(D + 2) == 0x4EF9 && get32(D + 4) == L + 0x100);
    CHECK(get16(D + 8) == 0x4EB9 && get32(D + 10) == L + 0x104);
    CHECK(get16(D + 0x0E) == 0x6000 && get16(D + 0x10) == 6);
    CHECK(get16(D + 0x12) == 0x4AFC && mem[D + 0x14] == 0x55 && get16(D + 0x16) == 0x1234 && get32(D + 0x18) == 0xCAFEBABE);
    CHECK(get32(D + 0x1C) == D + 0x40 && get32(D + 0x20) == L + 0x108);
    CHECK(get16(D + 0x24) == 0x4E71 && get16(D + 0x26) == 0x4E71 && get16(D + 0x28) == 0x4E71);
    CHECK(mem[D + 0x2A] == 0 && mem[D + 0x2C] == 0 && mem[D + 0x2D] == 0 && get16(D + 0x2E) == 0 && get32(D + 0x30) == 0);
    CHECK(get16(D + 0x34) == 0x4EB9 && get32(D + 0x36) == L + 0x10C && get16(D + 0x3A) == 0x4E71 && get16(D + 0x3C) == 0x4E71);
    CHECK(get16(D + 0x3E) == 0xAAAA);
    CHECK(mem[D + 0x60] == 0x05 && get16(D + 0x62) == 0x0011 && get32(D + 0x70) == 0x00010000);
    CHECK(mem[D + 0x74] == 0xAF && get16(D + 0x76) == 0x00A0);
    CHECK(!memcmp(mem + D + 0x80, "ABC", 3) && mem[D + 0x83] == 0xAA);
    CHECK(get32(L + 0x110) == D + 0x90);
    CHECK(get16(D + 0xA0) == 0x2222 && get16(D + 0xA2) == 0xAAAA && get16(D + 0xA4) == 0x4444);
    CHECK(mem[D + 0xA6] == 0x77);
    CHECK(get16(D + 0xB0) == 0x4E71 && get16(D + 0xB2) == 0x6000 && get16(D + 0xB4) == 8);
    CHECK(get16(D + 0xA8) == 0x5555 && get32(D + 0xAC) == L + 0x190);
    /* an unbalanced list is refused */
    p = 0x11000; W(0x4000 | 28); W(0);
    CHECK(rr_resload_patch(&r, 0x11000, D) == RR_RESLOAD_REFUSED);
    /* the debugging aids leave memory alone (WHDLoad without a freezer) and the list goes on past PL_BELL's time word */
    put16(D + 0xC0, 0x1111); put16(D + 0xC2, 0x2222);
    p = 0x11100; CMD(26, 0xC0); CMD(27, 0xC2); W(50); CMD(7, 0xC4); W(0x3333); W(0);
    CHECK(rr_resload_patch(&r, 0x11100, D) == RR_RESLOAD_RETURN);
    CHECK(get16(D + 0xC0) == 0x1111 && get16(D + 0xC2) == 0x2222 && get16(D + 0xC4) == 0x3333);
}

/* Two segments as LoadSeg leaves them: [size][next BPTR][data]; offsets run across both. */
static void patch_segments(void) {
    RrResload r = make(17, 0);
    uint32_t s1 = 0x30000, s2 = 0x31000;
    put32(s1, 8 + 0x20); put32(s1 + 4, (s2 + 4) >> 2);
    put32(s2, 8 + 0x40); put32(s2 + 4, 0);
    uint32_t p = 0x12000;
    CMD(7, 0x04); W(0xBEEF);      /* in the first segment */
    CMD(7, 0x24); W(0xF00D);      /* 0x24 - 0x20 = 4 into the second */
    W(0);
    uint32_t regs[16] = {0};
    regs[8] = 0x12000; regs[9] = (s1 + 4) >> 2;
    CHECK(rr_resload_call(&r, 0x74, regs) == RR_RESLOAD_RETURN);
    CHECK(get16(s1 + 8 + 4) == 0xBEEF && get16(s2 + 8 + 4) == 0xF00D);
    p = 0x12100; CMD(7, 0x100); W(1); W(0);
    regs[8] = 0x12100;
    CHECK(rr_resload_call(&r, 0x74, regs) == RR_RESLOAD_REFUSED);
}

/* An executable in memory: a code hunk with a pointer to the data hunk, a data hunk pointing back, a BSS hunk. */
static uint32_t write_executable(uint32_t a) {
    uint32_t p = a;
    LONG(0x3F3); LONG(0); LONG(3); LONG(0); LONG(2);
    LONG(2); LONG(1 | 0x40000000u); LONG(2);           /* code 2 longs, data 1 long (chip), BSS 2 longs */
    LONG(0x3E9); LONG(2); LONG(0x4E714E71); LONG(0x00000000);
    LONG(0x3EC); LONG(1); LONG(1); LONG(4); LONG(0);    /* code+4 -> data hunk */
    LONG(0x3F2);
    LONG(0x3EA); LONG(1); LONG(0x00000004);
    LONG(0x3FC); W(1); W(0); W(0); W(0);                /* short relocation: data+0 -> code hunk (+4) */
    LONG(0x3F2);
    LONG(0x3EB); LONG(2); LONG(0x3F2);
    return p - a;
}

/* The same executable without the HUNK_ENDs between its hunks (packers leave them out): same layout, same pointers. */
static void write_executable_without_ends(uint32_t a) {
    uint32_t p = a;
    LONG(0x3F3); LONG(0); LONG(3); LONG(0); LONG(2);
    LONG(2); LONG(1 | 0x40000000u); LONG(2);
    LONG(0x3E9); LONG(2); LONG(0x4E714E71); LONG(0x00000000);
    LONG(0x3EC); LONG(1); LONG(1); LONG(4); LONG(0);
    LONG(0x3EA); LONG(1); LONG(0x00000004);
    LONG(0x3FC); W(1); W(0); W(0); W(0);
    LONG(0x3EB); LONG(2); LONG(0x3F2);
}

static void relocate(void) {
    RrResload r = make(17, 0);
    uint32_t a = 0x40000, regs[16] = {0};
    memset(mem + a, 0xEE, 0x400);
    write_executable(a);
    regs[8] = a; regs[9] = 0;
    CHECK(rr_resload_call(&r, 0x50, regs) == RR_RESLOAD_RETURN);
    /* code at a (8 bytes), data at a+8 (4), BSS at a+12 (8) */
    CHECK(regs[0] == 20);
    CHECK(get32(a) == 0x4E714E71 && get32(a + 4) == a + 8);
    CHECK(get32(a + 8) == a + 4);
    CHECK(get32(a + 12) == 0 && get32(a + 16) == 0);
    memset(mem + a, 0xEE, 0x400);
    write_executable_without_ends(a);
    regs[8] = a; regs[9] = 0;
    CHECK(rr_resload_call(&r, 0x50, regs) == RR_RESLOAD_RETURN && regs[0] == 20);
    CHECK(get32(a + 4) == a + 8 && get32(a + 8) == a + 4 && get32(a + 12) == 0);
    regs[8] = a; regs[9] = 0;
    /* the data hunk is CHIP: with WHDLTAG_CHIPPTR it goes there, and the tag returns the length used */
    memset(mem + a, 0xEE, 0x400);
    write_executable(a);
    put32(0x50000, 0x88100000u); put32(0x50004, 0x60000); put32(0x50008, 0);
    regs[8] = a; regs[9] = 0x50000;
    CHECK(rr_resload_call(&r, 0x50, regs) == RR_RESLOAD_RETURN);
    CHECK(get32(a + 4) == 0x60000 && get32(0x60000) == a + 4 && get32(0x50004) == 4 && regs[0] == 16);
    /* LoadSeg layout, 8-byte alignment */
    memset(mem + a, 0xEE, 0x400);
    write_executable(a);
    put32(0x50100, 0x88100003u); put32(0x50104, 0xFFFFFFFFu);
    put32(0x50108, 0x88100002u); put32(0x5010C, 8); put32(0x50110, 0);
    regs[8] = a; regs[9] = 0x50100;
    CHECK(rr_resload_call(&r, 0x50, regs) == RR_RESLOAD_RETURN);
    /* segments: code [a: 8 bytes + 8 = 16], data [a+16: 4 + 8 = 12, placed on 16], BSS [a+32: 8 + 8 = 16]. The size longword is the hunk's
     * plus 8, as AmigaDOS stores it; the alignment pads only where the next segment goes. */
    CHECK(get32(a) == 16 && get32(a + 4) == (a + 16 + 4) >> 2 && get32(a + 8) == 0x4E714E71 && get32(a + 12) == a + 24);
    CHECK(get32(a + 16) == 12 && get32(a + 20) == (a + 32 + 4) >> 2 && get32(a + 24) == a + 12);
    CHECK(get32(a + 36) == 0 && regs[0] == 48);
    /* resload_PatchSeg counts its offsets with those sizes: offset 12 is the first byte of the BSS segment (code 8, data 4), not a byte
     * inside the data segment's padding (Alien Breed 3D's slave patched 8 bytes too early when the sizes were padded). */
    put16(0x50200, 0x8007); put16(0x50202, 12); put16(0x50204, 0x1234); put16(0x50206, 0);
    regs[8] = 0x50200; regs[9] = (a + 4) >> 2;
    CHECK(rr_resload_call(&r, 0x74, regs) == RR_RESLOAD_RETURN);
    CHECK(get16(a + 40) == 0x1234 && get32(a + 24) == a + 12);
}

static uint16_t crc_of(const unsigned char *data, size_t n) {
    uint16_t crc = 0;
    for (size_t i = 0; i < n; i++) {
        crc ^= data[i];
        for (int k = 0; k < 8; k++) crc = (crc & 1) ? (uint16_t)((crc >> 1) ^ 0xA001u) : (uint16_t)(crc >> 1);
    }
    return crc;
}

#define EXPMEM 0x80000u

static void kickstart(void) {
    for (unsigned k = 0; k < sizeof fake_kick; k++) fake_kick[k] = (unsigned char)(k * 13 + 5);
    fake_kick_crc = crc_of(fake_kick, sizeof fake_kick);
    uint32_t regs[16] = {0};
    RrResload r = make(17, 0);
    r.exp_mem = EXPMEM;
    r.exp_mem_size = 0x1000;
    memset(mem + EXPMEM, 0xDD, 0x1000);
    /* resload_LoadKick with the image the player has */
    puts_at(0x2000, "34005.a500");
    regs[0] = sizeof fake_kick; regs[1] = fake_kick_crc; regs[8] = 0x2000;
    int before = flushes;
    CHECK(rr_resload_call(&r, 0x68, regs) == RR_RESLOAD_RETURN);
    CHECK(!memcmp(mem + EXPMEM, fake_kick, sizeof fake_kick) && mem[EXPMEM + sizeof fake_kick] == 0xDD);
    CHECK(r.kick_loaded && r.kick_size == sizeof fake_kick && r.kick_crc == fake_kick_crc && !strcmp(r.kick_name, "34005.a500"));
    CHECK(flushes == before + 1);
    /* a mismatch is refused, names the image asked for, and touches no memory */
    memset(mem + EXPMEM, 0xDD, 0x1000);
    regs[0] = sizeof fake_kick; regs[1] = 0xF9E3; regs[8] = 0x2000;
    RrResload other = make(17, 0);
    other.exp_mem = EXPMEM;
    CHECK(rr_resload_call(&other, 0x68, regs) == RR_RESLOAD_REFUSED && !other.kick_loaded);
    CHECK(strstr(other.message, "512") && strstr(other.message, "F9E3") && strstr(other.message, "34005.a500"));
    CHECK(other.kick_wanted_size == sizeof fake_kick && other.kick_wanted_crc == 0xF9E3 && other.kick_wanted_count == 1);
    CHECK(!strcmp(other.kick_wanted_name, "34005.a500") && other.refused_offset == 0x68 && mem[EXPMEM] == 0xDD);
    regs[0] = 1024; regs[1] = fake_kick_crc;                               /* right CRC-16, wrong size */
    CHECK(rr_resload_call(&other, 0x68, regs) == RR_RESLOAD_REFUSED);
    RrResload tiny = make(17, 0);                                          /* ExpMem smaller than the image */
    tiny.exp_mem = EXPMEM; tiny.exp_mem_size = 256;
    regs[0] = sizeof fake_kick; regs[1] = fake_kick_crc;
    CHECK(rr_resload_call(&tiny, 0x68, regs) == RR_RESLOAD_REFUSED && strstr(tiny.message, "ExpMem") && mem[EXPMEM] == 0xDD);
    RrResload nowhere = make(17, 0);                                       /* the host gave no ExpMem */
    CHECK(rr_resload_call(&nowhere, 0x68, regs) == RR_RESLOAD_REFUSED && strstr(nowhere.message, "ExpMem"));
    RrResload old = make(10, 0);                                           /* LoadKick needs ws_Version 11 */
    old.exp_mem = EXPMEM;
    CHECK(rr_resload_call(&old, 0x68, regs) == RR_RESLOAD_REFUSED && strstr(old.message, "newer slave"));

    /* the header of a v16+ slave at 0x100000: ws_kickname at 42, ws_kicksize at 44, ws_kickcrc at 48 */
    uint32_t base = 0x100000;
    memset(mem + base, 0, 0x400);
    memcpy(mem + base + 4, "WHDLOADS", 8);
    put16(base + 42, 0x200); put32(base + 44, sizeof fake_kick); put16(base + 48, fake_kick_crc);
    puts_at(base + 0x200, "kick34005.A500");
    RrResload h = make(16, 0);
    h.exp_mem = EXPMEM;
    memset(mem + EXPMEM, 0xDD, 0x1000);
    kick_log[0] = 0;
    CHECK(rr_resload_load_slave_kickstart(&h) == RR_RESLOAD_RETURN && h.kick_loaded);
    CHECK(!memcmp(mem + EXPMEM, fake_kick, sizeof fake_kick) && !strcmp(kick_log, "kick34005.A500,"));
    CHECK(get16(base + 48) == fake_kick_crc);
    put16(base + 48, 0xF20B);                                              /* an image the player does not have */
    memset(mem + EXPMEM, 0xDD, 0x1000);
    CHECK(rr_resload_load_slave_kickstart(&h) == RR_RESLOAD_REFUSED && !h.kick_loaded && mem[EXPMEM] == 0xDD);
    CHECK(strstr(h.message, "512") && strstr(h.message, "F20B") && strstr(h.message, "kick34005.A500"));
    CHECK(h.kick_wanted_crc == 0xF20B && h.kick_wanted_count == 1);
    /* table mode (ws_kickcrc = 0xFFFF): the second pair is the player's; the CRC-16 is written back */
    put16(base + 42, 0x240); put16(base + 48, 0xFFFF);
    put16(base + 0x240, 0x1111); put16(base + 0x242, 0x280);
    put16(base + 0x244, fake_kick_crc); put16(base + 0x246, 0x290);
    put16(base + 0x248, 0xABCD); put16(base + 0x24A, 0x2A0);
    put16(base + 0x24C, 0);
    puts_at(base + 0x280, "kickA"); puts_at(base + 0x290, "kickB"); puts_at(base + 0x2A0, "kickC");
    kick_log[0] = 0;
    CHECK(rr_resload_load_slave_kickstart(&h) == RR_RESLOAD_RETURN && h.kick_loaded);
    CHECK(!strcmp(kick_log, "kickA,kickB,") && !memcmp(mem + EXPMEM, fake_kick, sizeof fake_kick));
    CHECK(get16(base + 48) == fake_kick_crc && !strcmp(h.kick_name, "kickB") && h.kick_crc == fake_kick_crc);
    /* a table without the player's image: all are tried in order and named, ws_kickcrc stays 0xFFFF */
    put16(base + 0x244, 0x2222);
    put16(base + 48, 0xFFFF);
    memset(mem + EXPMEM, 0xDD, 0x1000);
    kick_log[0] = 0;
    CHECK(rr_resload_load_slave_kickstart(&h) == RR_RESLOAD_REFUSED && !h.kick_loaded);
    CHECK(!strcmp(kick_log, "kickA,kickB,kickC,") && get16(base + 48) == 0xFFFF && mem[EXPMEM] == 0xDD);
    CHECK(h.kick_wanted_count == 3 && !strcmp(h.kick_wanted_name, "kickA") && h.kick_wanted_crc == 0x1111);
    CHECK(strstr(h.message, "1111 kickA") && strstr(h.message, "2222 kickB") && strstr(h.message, "ABCD kickC"));
    /* no Kickstart asked for: version below 16, or ws_kicksize 0 */
    kick_calls = 0;
    RrResload v15 = make(15, 0);
    v15.exp_mem = EXPMEM;
    CHECK(rr_resload_load_slave_kickstart(&v15) == RR_RESLOAD_RETURN && !v15.kick_loaded);
    put32(base + 44, 0);
    CHECK(rr_resload_load_slave_kickstart(&h) == RR_RESLOAD_RETURN && !h.kick_loaded && kick_calls == 0);
    /* a host without a Kickstart refuses */
    RrResloadHost bare = {NULL, rd, wr, lookup, save, NULL, on_flush, list_files_cb, NULL, NULL};
    RrResload b;
    rr_resload_init(&b, &bare, base, 17, 0);
    b.exp_mem = EXPMEM;
    regs[0] = sizeof fake_kick; regs[1] = fake_kick_crc; regs[8] = 0x2000;
    CHECK(rr_resload_call(&b, 0x68, regs) == RR_RESLOAD_REFUSED && !b.kick_loaded);
}

/* A FileInfoBlock at `fib` as the layer fills it. */
static int fib_is(uint32_t fib, int32_t type, const char *name, uint32_t size) {
    return (int32_t)get32(fib + 4) == type && !strcmp((const char *)mem + fib + 8, name) && get32(fib + 124) == size &&
           (int32_t)get32(fib + 120) == type && get32(fib + 116) == 0 && get32(fib + 128) == (size + 511) / 512;
}

static void examine_and_list(void) {
    RrResload r = make(17, 0);
    r.time_days = 8035; r.time_mins = 790; r.time_ticks = 450;
    uint32_t regs[16] = {0}, fib = 0x9001;                  /* a FIB need not be long aligned */
    /* Examine of a file */
    memset(mem + 0x9000, 0xFF, 0x200);
    puts_at(0x2000, "main");
    regs[8] = 0x2000; regs[9] = fib;
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN && regs[0] == 0xFFFFFFFFu && regs[1] == 0);
    CHECK(fib_is(fib, -3, "main", 18) && get32(fib) == 0);
    CHECK(get32(fib + 132) == 8035 && get32(fib + 136) == 790 && get32(fib + 140) == 450);
    /* only the fields it has values for are written (the NUL of the name, an empty comment): the rest of the buffer, from
       offset 145 on, keeps what it held; a slave's block may end 240 bytes after the FIB (4D Sports Boxing) */
    CHECK(mem[fib + 144] == 0 && mem[fib - 1] == 0xFF && mem[fib + 145] == 0xFF && mem[fib + 224] == 0xFF && mem[fib + 259] == 0xFF);
    CHECK(mem[fib + 8 + 4] == 0 && mem[fib + 8 + 5] == 0xFF);               /* the name ends with its NUL, nothing is cleared after it */
    /* a file in a folder, spelled differently from the request */
    puts_at(0x2000, "SAVES/slot3");
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN && fib_is(fib, -3, "Slot3", 300));
    /* Examine of a folder (implied by the names), found without regard to case, named as the install spells it */
    puts_at(0x2000, "levels");
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN && fib_is(fib, 2, "levels", 0) && get32(fib) != 0);
    puts_at(0x2000, "LEVELS/deep");
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN && fib_is(fib, 2, "Deep", 0));   /* "Deep" sorts before "deep" */
    puts_at(0x2000, "");
    /* the data folder answers with the volume name, « WHDLoad », and the root's type, ST_ROOT (1), as WHDLoad 20.1 does and as
       AmigaDOS names a volume's root (an empty name read as the volume of an empty floppy drive: Street Rod 2, Leisure Suit Larry 5);
       a folder below it keeps its own name and ST_USERDIR (2) */
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN && fib_is(fib, 1, "WHDLoad", 0));
    puts_at(0x2000, "levels");
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN && fib_is(fib, 2, "levels", 0));
    /* absent: the error, with or without WHDLF_NoError */
    puts_at(0x2000, "levels/absent");
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN && regs[0] == 0 && regs[1] == RR_DOS_OBJECT_NOT_FOUND);
    CHECK(r.io_error == RR_DOS_OBJECT_NOT_FOUND);
    RrResload strict = make(17, 0x2);
    CHECK(rr_resload_call(&strict, 0x78, regs) == RR_RESLOAD_RETURN && regs[1] == RR_DOS_OBJECT_NOT_FOUND);
    puts_at(0x2000, "lev");                                                  /* a prefix of a name is not a folder */
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN && regs[0] == 0);
    RrResload old = make(14, 0);                                             /* Examine needs ws_Version 15 */
    CHECK(rr_resload_call(&old, 0x78, regs) == RR_RESLOAD_REFUSED && strstr(old.message, "newer slave"));

    /* ExNext over a folder of three files: sorted without regard to case, then the end, again and again */
    puts_at(0x2000, "saves");
    regs[8] = 0x2000; regs[9] = fib;
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN && fib_is(fib, 2, "saves", 0));
    uint32_t next[16] = {0};
    next[8] = fib;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0xFFFFFFFFu && next[1] == 0 && fib_is(fib, -3, "slot1", 100));
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0xFFFFFFFFu && fib_is(fib, -3, "SLOT2", 200));
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0xFFFFFFFFu && fib_is(fib, -3, "Slot3", 300));
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0 && next[1] == RR_DOS_NO_MORE_ENTRIES);
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0 && next[1] == RR_DOS_NO_MORE_ENTRIES);
    CHECK(fib_is(fib, -3, "Slot3", 300));                                    /* the failed call left the FIB alone */
    RrResload strict2 = make(17, 0x2);                                       /* the end is not an error that stops the slave */
    CHECK(rr_resload_call(&strict2, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0);
    /* the same walk with each name turned into a BCPL string between two calls, as a slave's file system does */
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN);
    for (int n = 0; n < 3; n++) {
        CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0xFFFFFFFFu);
        CHECK(!strcmp((const char *)mem + fib + 8, n == 0 ? "slot1" : n == 1 ? "SLOT2" : "Slot3"));
        memmove(mem + fib + 9, mem + fib + 8, 6);
        mem[fib + 8] = 5;
    }
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0 && next[1] == RR_DOS_NO_MORE_ENTRIES);
    /* folders among the entries; the data folder; two walks at once */
    uint32_t fib2 = 0xA000;
    puts_at(0x2000, ""); regs[9] = fib;
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN);
    puts_at(0x2100, "levels"); regs[8] = 0x2100; regs[9] = fib2;
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN);
    next[8] = fib;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && fib_is(fib, -3, "Disk.1", 4096));
    next[8] = fib2;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && fib_is(fib2, 2, "Deep", 0));
    next[8] = fib;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && fib_is(fib, 2, "levels", 0));
    next[8] = fib2;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && fib_is(fib2, -3, "l1.dat", 10));
    next[8] = fib;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && fib_is(fib, -3, "main", 18));
    next[8] = fib2;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && fib_is(fib2, -3, "L2.dat", 20));
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0 && next[1] == RR_DOS_NO_MORE_ENTRIES);
    next[8] = fib;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && fib_is(fib, 2, "saves", 0));
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0 && next[1] == RR_DOS_NO_MORE_ENTRIES);
    /* ExNext on the FIB of a file, or of nothing, is an error */
    puts_at(0x2000, "main"); regs[8] = 0x2000; regs[9] = fib;
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN);
    next[8] = fib;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0 && next[1] == RR_DOS_OBJECT_WRONG_TYPE);
    memset(mem + 0xB000, 0, 260);
    next[8] = 0xB000;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0 && next[1] == RR_DOS_OBJECT_WRONG_TYPE);
    /* the walk of a copy of a FIB goes on from where it was */
    puts_at(0x2000, "saves"); regs[8] = 0x2000; regs[9] = fib;
    CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN);
    next[8] = fib;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN);
    memcpy(mem + 0xB000, mem + fib, 260);
    next[8] = 0xB000;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && fib_is(0xB000, -3, "SLOT2", 200));
    next[8] = fib;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && fib_is(fib, -3, "SLOT2", 200));
    /* opening the same folders again and again reuses their walks */
    for (int k = 0; k < 40; k++) {
        char folder[32];
        snprintf(folder, sizeof folder, "%s", k % 3 == 0 ? "saves" : k % 3 == 1 ? "levels" : "levels/deep");
        puts_at(0x2000, folder); regs[8] = 0x2000; regs[9] = fib;
        CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN);
    }
    next[8] = fib;
    CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && next[0] == 0xFFFFFFFFu && fib_is(fib, -3, "slot1", 100));

    /* ListFiles: the names of the files of a folder, folders skipped, each followed by a 0 */
    memset(mem + 0xC000, 0xEE, 0x100);
    puts_at(0x2000, "levels");
    regs[0] = 64; regs[8] = 0x2000; regs[9] = 0xC000;
    CHECK(rr_resload_call(&r, 0x14, regs) == RR_RESLOAD_RETURN && regs[0] == 2 && regs[1] == 0 && r.io_error == 0);
    CHECK(!memcmp(mem + 0xC000, "l1.dat\0L2.dat\0", 14) && mem[0xC00E] == 0xEE);
    puts_at(0x2000, "");                                                     /* the data folder: files only */
    regs[0] = 64;
    CHECK(rr_resload_call(&r, 0x14, regs) == RR_RESLOAD_RETURN && regs[0] == 2 && !memcmp(mem + 0xC000, "Disk.1\0main\0", 12));
    puts_at(0x2000, "saves");
    regs[0] = 64;
    CHECK(rr_resload_call(&r, 0x14, regs) == RR_RESLOAD_RETURN && regs[0] == 3 && !memcmp(mem + 0xC000, "slot1\0SLOT2\0Slot3\0", 18));
    /* a buffer that holds only part of the names: filled as far as possible, the error says why */
    puts_at(0x2000, "levels");
    memset(mem + 0xC000, 0xEE, 0x100);
    regs[0] = 8;
    CHECK(rr_resload_call(&r, 0x14, regs) == RR_RESLOAD_RETURN && regs[0] == 1 && regs[1] == RR_DOS_BUFFER_OVERFLOW);
    CHECK(r.io_error == RR_DOS_BUFFER_OVERFLOW && !memcmp(mem + 0xC000, "l1.dat\0", 7) && mem[0xC007] == 0xEE);
    regs[0] = 14;                                                            /* exactly the room it needs */
    CHECK(rr_resload_call(&r, 0x14, regs) == RR_RESLOAD_RETURN && regs[0] == 2 && regs[1] == 0);
    /* a folder that is not there, a file instead of a folder. WHDLF_NoError ends the program for the second; the first may be the
       archive's empty folder, which an install of files does not hold (Cannon Fodder's saves): nothing is in it */
    puts_at(0x2000, "nowhere"); regs[0] = 64;
    CHECK(rr_resload_call(&r, 0x14, regs) == RR_RESLOAD_RETURN && regs[0] == 0 && regs[1] == RR_DOS_OBJECT_NOT_FOUND);
    puts_at(0x2000, "main"); regs[0] = 64;
    CHECK(rr_resload_call(&r, 0x14, regs) == RR_RESLOAD_RETURN && regs[0] == 0 && regs[1] == RR_DOS_OBJECT_WRONG_TYPE);
    puts_at(0x2000, "nowhere"); regs[0] = 64;
    CHECK(rr_resload_call(&strict, 0x14, regs) == RR_RESLOAD_RETURN && regs[0] == 0 && regs[1] == 0 && strict.io_error == 0);
    puts_at(0x2000, "main"); regs[0] = 64;
    CHECK(rr_resload_call(&strict, 0x14, regs) == RR_RESLOAD_ABORT && strstr(strict.message, "main"));
    /* a host with no listing: only the data folder exists, and a file is still found by name */
    RrResloadHost plain = {NULL, rd, wr, lookup, save, NULL, on_flush, NULL, NULL, NULL};
    RrResload p;
    rr_resload_init(&p, &plain, 0x100000, 17, 0);
    puts_at(0x2000, "main"); regs[8] = 0x2000; regs[9] = fib;
    CHECK(rr_resload_call(&p, 0x78, regs) == RR_RESLOAD_RETURN && fib_is(fib, -3, "main", 18));
    puts_at(0x2000, ""); regs[0] = 64; regs[9] = 0xC000;
    CHECK(rr_resload_call(&p, 0x14, regs) == RR_RESLOAD_RETURN && regs[0] == 0 && regs[1] == 0);
}

static void empty_folders(void) {
    RrResloadHost host = {NULL, rd, wr, lookup, save, NULL, on_flush, list_with_folders, NULL, NULL};
    RrResload r;
    rr_resload_init(&r, &host, 0x100000, 17, 0);
    uint32_t regs[16] = {0}, next[16] = {0}, fib = 0x9000;
    regs[9] = fib;
    const char *folders[][2] = {{"highs", "highs"}, {"HIGHS/pinball", "Pinball"}, {"save", "Save"}};
    for (int k = 0; k < 3; k++) {
        puts_at(0x2000, folders[k][0]); regs[8] = 0x2000;
        CHECK(rr_resload_call(&r, 0x78, regs) == RR_RESLOAD_RETURN && regs[0] == 0xFFFFFFFFu && fib_is(fib, 2, folders[k][1], 0));
        next[8] = fib;                                                       /* one entry in « highs », none in the two others */
        CHECK(rr_resload_call(&r, 0x7C, next) == RR_RESLOAD_RETURN && (k ? next[0] == 0 && next[1] == RR_DOS_NO_MORE_ENTRIES : fib_is(fib, 2, "Pinball", 0)));
    }
    puts_at(0x2000, "Save"); regs[0] = 64; regs[8] = 0x2000; regs[9] = 0xC000; /* ListFiles: a folder, and empty */
    CHECK(rr_resload_call(&r, 0x14, regs) == RR_RESLOAD_RETURN && regs[0] == 0 && regs[1] == 0);
    puts_at(0x2000, "Save/"); regs[8] = 0x2000; regs[9] = 0x3000;             /* its name is no file's */
    CHECK(rr_resload_call(&r, 0x08, regs) == RR_RESLOAD_RETURN && regs[0] == 0 && regs[1] == RR_DOS_OBJECT_NOT_FOUND);
}

static unsigned char *read_all(const char *path, uint32_t *size) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    unsigned char *d = (unsigned char *)malloc((size_t)n + 1);
    *size = (uint32_t)fread(d, 1, (size_t)n, f);
    fclose(f);
    return d;
}

/* RNC1: LoadFileDecrunch from a file, Decrunch in memory, GetFileSizeDec, and a damaged copy refused. */
static void rnc1(void) {
    RrResload r = make(17, 0);
    uint32_t regs[16] = {0};
    puts_at(0x2300, "packed");
    regs[8] = 0x2300; regs[9] = 0x100000;
    CHECK(rr_resload_call(&r, 0x70, regs) == RR_RESLOAD_RETURN && regs[0] == expected_size);
    regs[8] = 0x2300; regs[9] = 0x100000;
    CHECK(rr_resload_call(&r, 0x1C, regs) == RR_RESLOAD_RETURN && regs[0] == expected_size);
    CHECK(!memcmp(mem + 0x100000, expected_file, expected_size));
    memcpy(mem + 0x200000, packed_file, packed_size);
    regs[8] = 0x200000; regs[9] = 0x300000;
    CHECK(rr_resload_call(&r, 0x18, regs) == RR_RESLOAD_RETURN && regs[0] == expected_size);
    CHECK(!memcmp(mem + 0x300000, expected_file, expected_size));
    mem[0x200000 + packed_size - 1] ^= 0x40;                  /* a damaged packed byte: its CRC no longer matches */
    CHECK(rr_resload_call(&r, 0x18, regs) == RR_RESLOAD_REFUSED && strstr(r.message, "CRC"));
}

/* Further packed formats (Crunch-Mania): resload_Decrunch in memory gives the plain bytes; the stream cut short is refused. */
static void decrunch_pair(const char *packed_path, const char *plain_path) {
    uint32_t packed_n = 0, plain_n = 0;
    unsigned char *packed = read_all(packed_path, &packed_n), *plain = read_all(plain_path, &plain_n);
    CHECK(packed && plain);
    if (!packed || !plain) return;
    RrResload r = make(17, 0);
    uint32_t regs[16] = {0};
    memcpy(mem + 0x200000, packed, packed_n);
    regs[8] = 0x200000; regs[9] = 0x300000;
    CHECK(rr_resload_call(&r, 0x18, regs) == RR_RESLOAD_RETURN && regs[0] == plain_n);
    CHECK(!memcmp(mem + 0x300000, plain, plain_n));
    const int imploder = !memcmp(packed, "IMP!", 4);
    if (imploder) {
        /* The stored checksum alone wrong (Body Blows (AGA), Disk.3): the stream lands, the same bytes come out. */
        mem[0x200000 + packed_n - 1] ^= 0x01;
        memset(mem + 0x300000, 0, plain_n);
        regs[8] = 0x200000; regs[9] = 0x300000;
        CHECK(rr_resload_call(&r, 0x18, regs) == RR_RESLOAD_RETURN && regs[0] == plain_n);
        CHECK(!memcmp(mem + 0x300000, plain, plain_n));
        memcpy(mem + 0x200000, packed, packed_n);
        mem[0x200000 + 7] = (unsigned char)(mem[0x200000 + 7] + 2);   /* the unpacked size two bytes long: the checksum differs and the stream no longer lands */
    } else mem[0x200000 + 13] = (unsigned char)(mem[0x200000 + 13] - 2); /* the packed size two bytes short: the stream no longer lands */
    regs[8] = 0x200000; regs[9] = 0x300000;
    CHECK(rr_resload_call(&r, 0x18, regs) == RR_RESLOAD_REFUSED && strstr(r.message, imploder ? "Imploder" : "Crunch-Mania"));
    free(packed);
    free(plain);
}

/* resload_SetCPU ($60) switches the instruction cache of a CPU that has one, through the same host call as resload_SetCACR ($10). */
static uint32_t cache_control;
static uint32_t cacr_cb(void *user, uint32_t value, uint32_t mask) {
    const uint32_t before = cache_control;
    (void)user;
    cache_control = (before & ~mask) | (value & mask);
    return before;
}
static uint32_t set_cpu(RrResload *r, uint32_t modes, uint32_t mask) {
    uint32_t regs[16] = {modes, mask};
    CHECK(rr_resload_call(r, 0x60, regs) == RR_RESLOAD_RETURN);
    return regs[0];
}
static void cpu_modes(void) {
    RrResload r = make(17, 0);
    CHECK(set_cpu(&r, 0x100, 0x100) == 0);                                  /* a 68000: no cache, nothing answered */
    r.host.cacr = cacr_cb;
    CHECK(set_cpu(&r, 0x102, 0x303) == 0 && cache_control == 1);            /* the cache on, the other modes left out */
    CHECK(set_cpu(&r, 0, 0) == 0x100 && cache_control == 1);                /* an empty mask only asks */
    CHECK(set_cpu(&r, 0, 0x003) == 0x100 && cache_control == 1);            /* a mask without the cache leaves it */
    cache_control = 3;                                                      /* frozen: still « on », the freeze kept */
    CHECK(set_cpu(&r, 0, 0x100) == 0x100 && cache_control == 2);
    CHECK(set_cpu(&r, 0x100, 0x100) == 0 && cache_control == 3);
}

/* No key ends the game: ws_keyexit, and the comparisons of a slave with a key of its own that lead to resload_Abort(TDREASON_OK). */
static uint32_t words_at(uint32_t at, const uint16_t *words, unsigned n) {
    for (unsigned k = 0; k < n; k++, at += 2) put16(at, words[k]);
    return at;
}
#define WORDS(at, ...) words_at(at, (const uint16_t[]){__VA_ARGS__}, sizeof (const uint16_t[]){__VA_ARGS__} / 2)

static void quit_key(void) {
    RrResload r = make(17, 0);
    const uint32_t base = r.slave_base, code = base + 0x40;
    memset(mem + base, 0, 0x400);
    mem[base + 30] = 0x5F; mem[base + 31] = 0x59;
    /* cmpi.b #$59,d0; bne.b over; pea -1.w; move.l resload(pc),-(a7); addq.l #4,(a7); rts */
    const uint32_t over = WORDS(code, 0x0C00, 0x59, 0x660C, 0x4878, 0xFFFF, 0x2F3A, 0x0010, 0x5897, 0x4E75);
    /* cmpi.b #$5D,address.l; beq.w to: move.l #-1,-(a7); bra.b to: movea.l resload(pc),a2; jmp 4(a2) */
    const uint32_t far_at = over;
    WORDS(far_at, 0x0C39, 0x5D, 0x0001, 0x2345, 0x6700, 0x0006, 0x4E71, 0x4E75, 0x2F3C, 0xFFFF, 0xFFFF, 0x6002, 0x4E71, 0x247A, 0x0010, 0x4EEA, 0x0004);
    /* Kept: a trainer's key (F9), a debug key (reason 5), a digit that quits, a -1 given to another service, a comparison with memory. */
    const uint32_t trainer = WORDS(base + 0x100, 0x0C00, 0x58, 0x6606, 0x33FC, 0x00F0, 0x00DF, 0xF180, 0x4E75);
    const uint32_t digit = WORDS(trainer, 0x0C00, 0x5F, 0x660C, 0x4878, 0x0005, 0x2F3A, 0x0010, 0x5897, 0x4E75);
    const uint32_t other = WORDS(digit, 0x0C00, 0x32, 0x660C, 0x4878, 0xFFFF, 0x2F3A, 0x0010, 0x5897, 0x4E75);
    const uint32_t pointer = WORDS(other, 0x0C00, 0x59, 0x660C, 0x4878, 0xFFFF, 0x2F3A, 0x0010, 0x5097, 0x4E75);
    WORDS(pointer, 0x0C10, 0x59, 0x660C, 0x4878, 0xFFFF, 0x2F3A, 0x0010, 0x5897, 0x4E75);
    /* Changed too: a key's release ($D9, Cytron), and one instruction before the end (Lost Patrol's colour, Wild Streets' interrupts). Kept: a write elsewhere. */
    const uint32_t release = base + 0x200;
    const uint32_t colour = WORDS(release, 0x0C01, 0xD9, 0x660C, 0x4878, 0xFFFF, 0x2F3A, 0x0010, 0x5897, 0x4E75);
    const uint32_t masked = WORDS(colour, 0x0C00, 0x59, 0x6614, 0x33FC, 0x0090, 0x00DF, 0xF180, 0x4878, 0xFFFF, 0x247A, 0x0010, 0x4EEA, 0x0004);
    const uint32_t elsewhere = WORDS(masked, 0x0C00, 0x5D, 0x6610, 0x46FC, 0x2700, 0x4878, 0xFFFF, 0x2F3A, 0x0010, 0x5897, 0x4E75);
    WORDS(elsewhere, 0x0C00, 0x59, 0x6614, 0x33FC, 0x0090, 0x0000, 0x1234, 0x4878, 0xFFFF, 0x2F3A, 0x0010, 0x5897, 0x4E75);
    static unsigned char before[0x400];
    memcpy(before, mem + base, sizeof before);
    CHECK(rr_resload_remove_quit_key(&r, 0x400) == 5);
    CHECK(mem[base + 30] == 0x5F && mem[base + 31] == RR_RESLOAD_NO_KEY);
    CHECK(get16(code + 2) == RR_RESLOAD_NO_KEY && get16(far_at + 2) == RR_RESLOAD_NO_KEY);
    before[31] = before[0x43] = before[far_at - base + 3] = RR_RESLOAD_NO_KEY;
    before[release - base + 3] = before[colour - base + 3] = before[masked - base + 3] = RR_RESLOAD_NO_KEY;
    CHECK(!memcmp(before, mem + base, sizeof before));             /* nothing else moved */
    CHECK(rr_resload_remove_quit_key(&r, 0x400) == 0);
    RrResload old = make(3, 0);                                    /* before version 4 the structure has no key: the byte is the slave's own */
    memset(mem + base, 0, 0x400);
    mem[base + 31] = 0x59;
    CHECK(old.slave_base == base && rr_resload_remove_quit_key(&old, 0x400) == 0 && mem[base + 31] == 0x59);
}

int main(int argc, char **argv) {
    files_and_disks();
    crc_and_control();
    packed_formats();
    refusals();
    cpu_modes();
    patches();
    patch_segments();
    relocate();
    kickstart();
    examine_and_list();
    empty_folders();
    quit_key();
    if (argc > 2) {
        packed_file = read_all(argv[1], &packed_size);
        expected_file = read_all(argv[2], &expected_size);
        CHECK(packed_file && expected_file);
        if (packed_file && expected_file) rnc1();
    }
    for (int i = 3; i + 1 < argc; i += 2) decrunch_pair(argv[i], argv[i + 1]);
    printf("%s (%d failures)\n", failures ? "FAILED" : "OK", failures);
    return failures;
}
