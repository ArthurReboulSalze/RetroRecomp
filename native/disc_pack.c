/* The discs a game holds (native/disc_pack.h, retrorecomp/disc_pack.py). Retro-Recomp's own code, MIT. */
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#define seek64 _fseeki64
#define tell64 _ftelli64
#else
#define _FILE_OFFSET_BITS 64
#include <unistd.h>
#define seek64 fseeko
#define tell64 ftello
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "disc_pack.h"
#include "zstd.h"

enum { TRAILER = 64, DISC_ROW = 8, TRACK_ROW = 36, MAX_DISCS = 16, MAX_TRACKS = 99, SECTORS = 1, BLOCKS = 2 };
enum { BLOCK_SECTORS = 8, BLOCK_BYTES = BLOCK_SECTORS * 2352, INDEX_HEAD = 16, INDEX_ROW = 8, STORED = 0, ZSTD = 1, FLAC = 2, DATA = 3, KEPT = 4, SOUND_MEMORY = 256 << 10 };
#define TABLE_MOST (8u + MAX_DISCS * (DISC_ROW + MAX_TRACKS * TRACK_ROW) + INDEX_HEAD + (8u << 20))

typedef struct {
    int tracks;
    int32_t leadout;
    RrDiscTrack track[MAX_TRACKS];
    uint32_t block[MAX_TRACKS];     /* version 2: the first block of each track */
} Disc;

typedef struct { uint64_t at; uint32_t held, check, codec; } Block;       /* its place from the start of the pack */

struct RrDiscPack {
    FILE *file;
    long long base;                 /* of the pack in the file */
    int discs;
    Disc disc[MAX_DISCS];
    const char *fault;
    uint32_t blocks;                /* 0 in version 1 */
    Block *block;
    ZSTD_DCtx *zstd;
    uint32_t tick, used[KEPT], kept[KEPT];          /* when each block in memory was last read, and which it is */
    uint8_t in[RR_DISC_FLAC_HEADER + BLOCK_BYTES], data[KEPT][BLOCK_BYTES];
    uint8_t sound[SOUND_MEMORY];    /* dr_flac's */
};

static uint32_t le32(const uint8_t *p) { return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }
static uint64_t le64(const uint8_t *p) { return le32(p) | (uint64_t)le32(p + 4) << 32; }

static uint32_t crc32(const uint8_t *data, uint32_t size) {
    static uint32_t table[256];
    if (!table[1])
        for (uint32_t n = 256; n--;) {              /* table[1] last */
            uint32_t v = n;
            for (int bit = 0; bit < 8; bit++) v = v >> 1 ^ (v & 1 ? 0xedb88320u : 0);
            table[n] = v;
        }
    uint32_t v = ~0u;
    while (size--) v = v >> 8 ^ table[(v ^ *data++) & 255];
    return ~v;
}

/* SHA-256 (FIPS 180-4) of the table and the index: a few hundred KiB for a full disc. */
static uint32_t turn(uint32_t x, int n) { return x >> n | x << (32 - n); }

static void sha256_block(uint32_t state[8], const uint8_t *p) {
    static const uint32_t k[64] = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74,
        0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d,
        0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e,
        0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5,
        0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};
    uint32_t w[64], v[8];
    for (int i = 0; i < 16; i++) w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 | (uint32_t)p[4 * i + 2] << 8 | p[4 * i + 3];
    for (int i = 16; i < 64; i++)
        w[i] = w[i - 16] + (turn(w[i - 15], 7) ^ turn(w[i - 15], 18) ^ w[i - 15] >> 3) + w[i - 7] + (turn(w[i - 2], 17) ^ turn(w[i - 2], 19) ^ w[i - 2] >> 10);
    memcpy(v, state, sizeof v);
    for (int i = 0; i < 64; i++) {
        const uint32_t a = v[7] + (turn(v[4], 6) ^ turn(v[4], 11) ^ turn(v[4], 25)) + ((v[4] & v[5]) ^ (~v[4] & v[6])) + k[i] + w[i];
        const uint32_t b = (turn(v[0], 2) ^ turn(v[0], 13) ^ turn(v[0], 22)) + ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
        memmove(v + 1, v, 7 * sizeof *v);
        v[4] += a;
        v[0] = a + b;
    }
    for (int i = 0; i < 8; i++) state[i] += v[i];
}

static void sha256(const uint8_t *data, size_t size, uint8_t out[32]) {
    uint32_t state[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    uint8_t last[128] = {0};
    size_t left = size;
    for (; left >= 64; left -= 64, data += 64) sha256_block(state, data);
    memcpy(last, data, left);
    last[left] = 0x80;
    const size_t end = left < 56 ? 64 : 128;
    for (int i = 0; i < 8; i++) last[end - 1 - i] = (uint8_t)((uint64_t)size * 8 >> 8 * i);
    for (size_t at = 0; at < end; at += 64) sha256_block(state, last + at);
    for (int i = 0; i < 32; i++) out[i] = (uint8_t)(state[i / 4] >> (24 - 8 * (i % 4)));
}

static FILE *open_file(const char *path) {
#ifdef _WIN32
    wchar_t *wide = malloc(32768 * sizeof *wide);
    FILE *file = NULL;
    if (wide && (path ? MultiByteToWideChar(CP_UTF8, 0, path, -1, wide, 32768) > 0 : (GetModuleFileNameW(NULL, wide, 32768) - 1u) < 32767u))
        file = _wfopen(wide, L"rb");
    free(wide);
    return file;
#else
    return fopen(path ? path : "/proc/self/exe", "rb");
#endif
}

/* Version 2: the index after the table. `body` is what the blocks take. */
static const char *read_index(RrDiscPack *pack, const uint8_t *p, size_t size, uint64_t body) {
    uint32_t blocks = 0;
    uint64_t at = 0;
    for (int d = 0; d < pack->discs; d++)
        for (int t = 0; t < pack->disc[d].tracks; t++) {
            const RrDiscTrack *track = &pack->disc[d].track[t];
            pack->disc[d].block[t] = blocks;
            blocks += (uint32_t)(track->start - track->stored + track->length + BLOCK_SECTORS - 1) / BLOCK_SECTORS;
        }
    if (size < INDEX_HEAD || le32(p) != BLOCK_SECTORS || le32(p + 4) != blocks || size - INDEX_HEAD != (size_t)blocks * INDEX_ROW) return "a disc index of another form";
    pack->block = malloc(blocks * sizeof *pack->block);
    if (!pack->block) return "no memory for the disc index";
    pack->blocks = blocks;
    p += INDEX_HEAD;
    int d = 0, t = 0;                               /* the track of the block */
    for (uint32_t n = 0; n < blocks; n++, p += INDEX_ROW) {
        while (n == (t + 1 < pack->disc[d].tracks ? pack->disc[d].block[t + 1] : d + 1 < pack->discs ? pack->disc[d + 1].block[0] : blocks))
            if (++t == pack->disc[d].tracks) { t = 0; d++; }
        Block *block = &pack->block[n];
        *block = (Block){at, le32(p) & 0xffffff, le32(p + 4), le32(p) >> 24};
        if (block->codec > DATA || !block->held || block->held > BLOCK_BYTES
            || (block->codec == DATA && (pack->disc[d].track[t].kind != RR_DISC_MODE1 || pack->disc[d].track[t].sector_bytes != 2352))) return "a damaged disc index";
        at += block->held;
    }
    if (at != body) return "a damaged disc index";
    memset(pack->kept, 0xff, sizeof pack->kept);
    pack->zstd = ZSTD_createDCtx();
    return pack->zstd ? NULL : "no memory to read the disc";
}

static const char *read_table(RrDiscPack *pack, const uint8_t *table, uint32_t size, uint64_t body, uint32_t version) {
    uint64_t stream = 0;                            /* version 2: the sectors, one track after another */
    const uint8_t *p = table, *end = table + size;
    if (size < 8 || le32(p + 4)) return "a disc table of another form";
    pack->discs = (int)le32(p);
    if (pack->discs < 1 || pack->discs > MAX_DISCS) return "an impossible number of discs";
    p += 8;
    for (int d = 0; d < pack->discs; d++) {
        Disc *disc = &pack->disc[d];
        if (end - p < DISC_ROW) return "a short disc table";
        disc->tracks = (int)le32(p);
        disc->leadout = (int32_t)le32(p + 4);
        p += DISC_ROW;
        if (disc->tracks < 1 || disc->tracks > MAX_TRACKS || end - p < (ptrdiff_t)disc->tracks * TRACK_ROW) return "a short disc table";
        int32_t after = INT32_MIN;
        for (int t = 0; t < disc->tracks; t++, p += TRACK_ROW) {
            RrDiscTrack *track = &disc->track[t];
            *track = (RrDiscTrack){le32(p), le32(p + 4), le32(p + 8), (int32_t)le32(p + 12), (int32_t)le32(p + 16), (int32_t)le32(p + 20), (int32_t)le32(p + 24), le64(p + 28)};
            if (track->number != (uint32_t)t + 1 || track->kind > RR_DISC_MODE2 || (track->sector_bytes != 2352 && track->sector_bytes != 2336 && track->sector_bytes != 2048)
                || (track->kind == RR_DISC_AUDIO && track->sector_bytes != 2352) || track->length < 1 || track->index0 > track->stored || track->stored > track->start
                || track->index0 < -150 || track->start > 450000 || track->length > 450000 || track->index0 < after)
                return "a damaged track in the disc table";
            const uint64_t bytes = (uint64_t)(track->start - track->stored + track->length) * track->sector_bytes;
            if (version == SECTORS ? track->offset > body || bytes > body - track->offset : track->offset != stream) return "a track outside the disc pack";
            stream += bytes;
            after = track->start + track->length;
        }
        if (disc->leadout < after) return "a lead-out before the last track's end";
    }
    if (version == BLOCKS) return read_index(pack, p, (size_t)(end - p), body);
    return p == end ? NULL : "a disc table with something after it";
}

RrDiscPack *rr_disc_pack_open(const char *path, char *error, size_t error_size) {
    uint8_t trailer[TRAILER], digest[32], *table = NULL;
    const char *why = NULL;
    RrDiscPack *pack = calloc(1, sizeof *pack);
    if (!pack) why = "no memory for the disc table";
    else if (!(pack->file = open_file(path))) why = "the file of the discs cannot be opened";
    else if (seek64(pack->file, -(long long)TRAILER, SEEK_END) || (pack->base = tell64(pack->file)) < 0 || fread(trailer, 1, TRAILER, pack->file) != TRAILER
             || memcmp(trailer + 56, "RRDISCP1", 8))
        why = "this file holds no disc, or it was cut short";
    else {
        const uint64_t size = le64(trailer + 32), at = le64(trailer + 40);
        const uint32_t length = le32(trailer + 48), version = le32(trailer + 52);
        if (version != SECTORS && version != BLOCKS) why = "a disc pack of another version";
        else if (size > (uint64_t)pack->base || length > TABLE_MOST || at > size || size - at != length) why = "a damaged disc pack";
        else {
            pack->base -= (long long)size;
            table = malloc(length ? length : 1);
            if (!table || seek64(pack->file, pack->base + (long long)at, SEEK_SET) || fread(table, 1, length, pack->file) != length) why = "the disc table cannot be read";
            else {
                sha256(table, length, digest);
                why = memcmp(digest, trailer, sizeof digest) ? "a damaged disc table" : read_table(pack, table, length, at, version);
            }
        }
    }
    free(table);
    if (!why) return pack;
    if (error && error_size) snprintf(error, error_size, "%s", why);
    rr_disc_pack_close(pack);
    return NULL;
}

void rr_disc_pack_close(RrDiscPack *pack) {
    if (!pack) return;
    if (pack->file) fclose(pack->file);
    ZSTD_freeDCtx(pack->zstd);
    free(pack->block);
    free(pack);
}

const char *rr_disc_pack_fault(const RrDiscPack *pack) { return pack->fault; }

int rr_disc_pack_discs(const RrDiscPack *pack) { return pack->discs; }
int rr_disc_pack_tracks(const RrDiscPack *pack, int disc) { return disc >= 0 && disc < pack->discs ? pack->disc[disc].tracks : 0; }
int32_t rr_disc_pack_leadout(const RrDiscPack *pack, int disc) { return disc >= 0 && disc < pack->discs ? pack->disc[disc].leadout : 0; }
const RrDiscTrack *rr_disc_pack_track(const RrDiscPack *pack, int disc, int index) {
    return index >= 0 && index < rr_disc_pack_tracks(pack, disc) ? &pack->disc[disc].track[index] : NULL;
}

static int failed(RrDiscPack *pack, const char *why) {
    if (!pack->fault) pack->fault = why;
    return -1;
}

/* A block of `bytes` bytes of sectors (or of the data of its sectors), from memory or from the file; NULL when it is damaged. */
static const uint8_t *read_block(RrDiscPack *pack, uint32_t number, uint32_t bytes) {
    int slot = 0;
    for (int n = 0; n < KEPT; n++) {
        if (pack->kept[n] == number) {
            pack->used[n] = ++pack->tick;
            return pack->data[n];
        }
        if (pack->used[n] < pack->used[slot]) slot = n;
    }
    const Block *block = &pack->block[number];
    uint8_t *out = pack->data[slot], *in = block->codec == STORED ? out : pack->in + RR_DISC_FLAC_HEADER;
    pack->kept[slot] = ~0u;                         /* until it is whole */
    if (seek64(pack->file, pack->base + (long long)block->at, SEEK_SET) || fread(in, 1, block->held, pack->file) != block->held) {
        failed(pack, "the disc in this file cannot be read");
        return NULL;
    }
    const int whole = block->codec == STORED ? block->held == bytes : block->codec != FLAC ? ZSTD_decompressDCtx(pack->zstd, out, bytes, in, block->held) == bytes
                                                                                           : rr_disc_pack_flac(pack->in, block->held, out, bytes, pack->sound, sizeof pack->sound);
    if (!whole || crc32(out, bytes) != block->check) {
        failed(pack, "the disc in this file is damaged");
        return NULL;
    }
    pack->kept[slot] = number;
    pack->used[slot] = ++pack->tick;
    return out;
}

int rr_disc_pack_read(RrDiscPack *pack, int disc, int32_t sector, uint8_t *out, const RrDiscTrack **track) {
    if (track) *track = NULL;
    for (int t = rr_disc_pack_tracks(pack, disc) - 1; t >= 0; t--) {
        const RrDiscTrack *at = &pack->disc[disc].track[t];
        if (sector < at->index0) continue;
        if (sector >= at->start + at->length) return 0;
        if (track) *track = at;
        if (sector < at->stored) return 0;
        const uint32_t within = (uint32_t)(sector - at->stored);
        if (pack->blocks) {
            const uint32_t first = within / BLOCK_SECTORS * BLOCK_SECTORS, left = (uint32_t)(at->start + at->length - at->stored) - first;
            const uint32_t number = pack->disc[disc].block[t] + within / BLOCK_SECTORS;
            const int data = pack->block[number].codec == DATA;
            const uint32_t unit = data ? 2048 : at->sector_bytes;
            const uint8_t *block = read_block(pack, number, (left < BLOCK_SECTORS ? left : BLOCK_SECTORS) * unit);
            if (!block) return -1;
            memcpy(out + (data ? 16 : 0), block + (within - first) * unit, unit);
            if (data) rr_disc_pack_mode1(out, sector);
            return (int)at->sector_bytes;
        }
        const long long offset = pack->base + (long long)at->offset + (long long)within * at->sector_bytes;
        if (seek64(pack->file, offset, SEEK_SET) || fread(out, 1, at->sector_bytes, pack->file) != at->sector_bytes) return failed(pack, "the disc in this file cannot be read");
        return (int)at->sector_bytes;
    }
    return 0;
}
