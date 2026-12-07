/* Packing for the files the kit writes itself: the PNG of a screenshot (D43), the quick states of F8, the save menu and the last
 * session, and the save menu's pictures. A zlib stream with deflate's fixed codes, written and read here (no library): a state is
 * mostly the same bytes again (empty memory, tiles, tables), so it packs tens of times smaller, in one pass.
 *
 * A packed state:  0  4  « RRZS »
 *                  4  4  version (1)
 *                  8  4  the machine's own state's size in bytes
 *                 12     a zlib stream of the machine's own state file (its Adler-32 checked on reading)
 * The machine still writes and reads its own file (`state_file`): the kit packs it after a save and unpacks it, beside the state, for
 * a load. A file without the four letters is a state written before 1.15 (or by a machine whose state is served later, below): read
 * as it is. All little-endian. MIT, Retro-Recomp. */

/* ---- deflate with the fixed codes: what a game's picture and a machine's state need, and short ---- */
typedef struct { uint8_t *out; size_t at; uint32_t bits; int count; } PackBits;
static void pack_bits(PackBits *b, uint32_t value, int count) {
    b->bits |= value << b->count; b->count += count;
    while (b->count >= 8) { b->out[b->at++] = (uint8_t)b->bits; b->bits >>= 8; b->count -= 8; }
}
/* Huffman codes go most significant bit first. */
static void pack_code(PackBits *b, uint32_t code, int count) {
    uint32_t turned = 0;
    for (int i = 0; i < count; ++i) turned |= (code >> i & 1u) << (count - 1 - i);
    pack_bits(b, turned, count);
}
static void pack_symbol(PackBits *b, int symbol) {
    if (symbol < 144) pack_code(b, 0x30u + (uint32_t)symbol, 8);
    else if (symbol < 256) pack_code(b, 0x190u + (uint32_t)(symbol - 144), 9);
    else if (symbol < 280) pack_code(b, (uint32_t)(symbol - 256), 7);
    else pack_code(b, 0xC0u + (uint32_t)(symbol - 280), 8);
}
static void pack_match(PackBits *b, int length, int distance) {
    static const uint16_t lengths[30] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258, 259};
    static const uint8_t length_bits[29] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
    static const uint16_t distances[31] = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145,
                                           8193, 12289, 16385, 24577, 32769};
    int l = 0, d = 0;
    while (length >= lengths[l + 1]) ++l;
    pack_symbol(b, 257 + l);
    if (length_bits[l]) pack_bits(b, (uint32_t)(length - lengths[l]), length_bits[l]);
    while (distance >= distances[d + 1]) ++d;
    pack_code(b, (uint32_t)d, 5);
    if (d >= 4) pack_bits(b, (uint32_t)(distance - distances[d]), d / 2 - 1);
}
/* A zlib stream of `size` bytes into `out`, which holds size * 9 / 8 + 64. Returns its length, 0 without memory. */
static size_t pack_zlib(const uint8_t *in, size_t size, uint8_t *out) {
    enum { WINDOW = 32768, HASH = 32768, CHAIN = 256, LONGEST = 258 };   /* 256 candidates: a 1.3 MB state in about 30 ms */
    int32_t *head = (int32_t *)malloc((HASH + WINDOW) * sizeof *head), *before;
    if (!head) return 0;
    before = head + HASH;
    for (int i = 0; i < HASH; ++i) head[i] = -1;
    PackBits b = {out, 2, 0, 0};
    out[0] = 0x78; out[1] = 0x01;
    pack_bits(&b, 1, 1); pack_bits(&b, 1, 2);      /* the last block, fixed codes */
    for (size_t at = 0; at < size;) {
        size_t best = 0, from = 0;
        if (at + 3 <= size) {
            const uint32_t key = ((uint32_t)in[at] << 10 ^ (uint32_t)in[at + 1] << 5 ^ in[at + 2]) & (HASH - 1);
            const size_t most = size - at < LONGEST ? size - at : LONGEST;
            int32_t candidate = head[key];
            for (int turn = 0; turn < CHAIN && candidate >= 0 && at - (size_t)candidate <= WINDOW; ++turn) {
                size_t same = 0;
                while (same < most && in[(size_t)candidate + same] == in[at + same]) ++same;
                if (same > best) { best = same; from = (size_t)candidate; if (same == most) break; }
                const int32_t next = before[candidate & (WINDOW - 1)];
                if (next >= candidate) break;
                candidate = next;
            }
        }
        const size_t taken = best >= 3 ? best : 1;
        if (best >= 3) pack_match(&b, (int)best, (int)(at - from)); else pack_symbol(&b, in[at]);
        for (size_t i = 0; i < taken; ++i, ++at) if (at + 3 <= size) {
            const uint32_t key = ((uint32_t)in[at] << 10 ^ (uint32_t)in[at + 1] << 5 ^ in[at + 2]) & (HASH - 1);
            before[at & (WINDOW - 1)] = head[key]; head[key] = (int32_t)at;
        }
    }
    pack_symbol(&b, 256);
    if (b.count) pack_bits(&b, 0, 8 - b.count);
    free(head);
    uint32_t low = 1, high = 0;
    for (size_t i = 0; i < size; ++i) { low = (low + in[i]) % 65521; high = (high + low) % 65521; }
    const uint32_t sum = high << 16 | low;
    for (int i = 3; i >= 0; --i) out[b.at++] = (uint8_t)(sum >> 8 * i);
    return b.at;
}

/* ---- reading it back: the stream pack_zlib writes (fixed codes) and stored blocks; never more than `size` bytes out ---- */
typedef struct { const uint8_t *in; size_t length, at; uint32_t bits; int count; bool bad; } PackRead;
static uint32_t unpack_bits(PackRead *r, int count) {
    while (r->count < count) {
        if (r->at >= r->length) { r->bad = true; return 0; }
        r->bits |= (uint32_t)r->in[r->at++] << r->count; r->count += 8;
    }
    const uint32_t value = r->bits & ((1u << count) - 1u);
    r->bits >>= count; r->count -= count;
    return value;
}
/* One symbol of the fixed literal/length code: its bits come most significant first. */
static int unpack_symbol(PackRead *r) {
    uint32_t code = 0;
    for (int length = 1; length <= 9 && !r->bad; ++length) {
        code = code << 1 | unpack_bits(r, 1);
        if (length == 7 && code <= 23) return 256 + (int)code;
        if (length == 8 && code >= 0x30 && code <= 0xBF) return (int)code - 0x30;
        if (length == 8 && code >= 0xC0 && code <= 0xC7) return 280 + (int)(code - 0xC0);
        if (length == 9 && code >= 0x190) return 144 + (int)(code - 0x190);
    }
    r->bad = true;
    return -1;
}
/* A zlib stream of `length` bytes into exactly `size` bytes of `out`: false when damaged, cut, longer, or its sum differs. */
static bool unpack_zlib(const uint8_t *in, size_t length, uint8_t *out, size_t size) {
    static const uint16_t lengths[29] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
    static const uint8_t length_bits[29] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
    static const uint16_t distances[30] = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145,
                                           8193, 12289, 16385, 24577};
    if (length < 6 || (in[0] & 0x0F) != 8 || ((unsigned)in[0] << 8 | in[1]) % 31 || (in[1] & 0x20)) return false;
    PackRead r = {in, length - 4, 2, 0, 0, false};
    size_t at = 0;
    for (bool last = false; !last && !r.bad;) {
        last = unpack_bits(&r, 1) != 0;
        const uint32_t kind = unpack_bits(&r, 2);
        if (kind == 0) {                               /* stored */
            r.bits = 0; r.count = 0;
            if (r.at + 4 > r.length) return false;
            const size_t n = (size_t)r.in[r.at] | (size_t)r.in[r.at + 1] << 8;
            if ((n ^ ((size_t)r.in[r.at + 2] | (size_t)r.in[r.at + 3] << 8)) != 0xFFFF || r.at + 4 + n > r.length || at + n > size) return false;
            memcpy(out + at, r.in + r.at + 4, n); at += n; r.at += 4 + n;
            continue;
        }
        if (kind != 1) return false;                   /* dynamic codes: never written here */
        for (;;) {
            const int symbol = unpack_symbol(&r);
            if (r.bad) return false;
            if (symbol < 256) { if (at >= size) return false; out[at++] = (uint8_t)symbol; continue; }
            if (symbol == 256) break;
            if (symbol > 285) return false;
            const size_t n = lengths[symbol - 257] + unpack_bits(&r, length_bits[symbol - 257]);
            uint32_t d = 0;
            for (int i = 0; i < 5; ++i) d = d << 1 | unpack_bits(&r, 1);
            if (d > 29) return false;
            const size_t back = distances[d] + (d >= 4 ? unpack_bits(&r, (int)d / 2 - 1) : 0);
            if (r.bad || back > at || n > size - at) return false;
            for (size_t i = 0; i < n; ++i, ++at) out[at] = out[at - back];      /* overlapping copies repeat, as deflate means */
        }
    }
    if (r.bad || at != size) return false;
    uint32_t low = 1, high = 0;
    for (size_t i = 0; i < size; ++i) { low = (low + out[i]) % 65521; high = (high + low) % 65521; }
    const uint8_t *sum = in + length - 4;
    return ((uint32_t)sum[0] << 24 | (uint32_t)sum[1] << 16 | (uint32_t)sum[2] << 8 | sum[3]) == (high << 16 | low);
}

/* ---- files ---- */
enum { PACK_PATH = 32768 + 16 };      /* the longest path the kit takes, and a suffix */
/* A whole file into memory (malloc'd; NULL when missing, empty, unreadable or over `most` bytes). */
static uint8_t *pack_read_file(const wchar_t *path, size_t most, size_t *size) {
    FILE *file = rr_fopen(path, L"rb");
    if (!file) return NULL;
    uint8_t *data = NULL;
    long length = fseek(file, 0, SEEK_END) == 0 ? ftell(file) : -1;
    if (length > 0 && (unsigned long)length <= most && fseek(file, 0, SEEK_SET) == 0 && (data = (uint8_t *)malloc((size_t)length)) &&
        fread(data, 1, (size_t)length, file) != (size_t)length) { free(data); data = NULL; }
    fclose(file);
    if (data) *size = (size_t)length;
    return data;
}
/* `parts` written to `path` through a temporary beside it, then put in its place: a failure leaves the old file whole. */
static bool pack_write_file(const wchar_t *path, const void *const *parts, const size_t *sizes, int count) {
    static wchar_t spare[PACK_PATH];
    if (rr_wide_copy(spare, sizeof spare / sizeof *spare, path) || rr_wide_append(spare, sizeof spare / sizeof *spare, L".tmp")) return false;
    FILE *file = rr_fopen(spare, L"wb");
    bool ok = file != NULL;
    for (int i = 0; ok && i < count; ++i) ok = !sizes[i] || fwrite(parts[i], 1, sizes[i], file) == sizes[i];
    if (file) ok = fclose(file) == 0 && ok;
    if (ok && rr_replace(spare, path)) return true;
    rr_remove(spare);
    return false;
}

/* The packed part of a file, after its `skip` bytes of header, into exactly `size` bytes of `out` (the self-tests read the
 * kit's files with it). */
bool rrhk_unpack_file(const wchar_t *path, size_t skip, void *out, size_t size) {
    size_t length = 0;
    uint8_t *file = pack_read_file(path, (size_t)1 << 30, &length);
    const bool ok = file && length > skip && unpack_zlib(file + skip, length - skip, (uint8_t *)out, size);
    free(file);
    return ok;
}

/* ---- the quick states ---- */
/* PACK_RATIO_MOST: the reader takes fixed codes and stored blocks only, which never give more than 258 bytes for 13 bits read
 * (the longest match, length code 285 and distance code 0: about 159 bytes a byte; the save menu's review, N2): a size the stream
 * could not give is refused before anything is allocated for it. rrhk_pack_refused counts those refusals (the self-test reads it). */
enum { PACK_HEAD = 12, PACK_STATE_MOST = 512u << 20, PACK_RATIO_MOST = 160 };
int rrhk_pack_refused;
static const char pack_magic[4] = {'R', 'R', 'Z', 'S'};

/* The machine's own state file, beside `path`, for its save or load: `<path>.raw`. */
static bool pack_raw_name(wchar_t *raw, size_t capacity, const wchar_t *path) {
    return !rr_wide_copy(raw, capacity, path) && !rr_wide_append(raw, capacity, L".raw");
}

/* F8, F9, the save menu and the last session save and load a state through here. A machine whose state is served later
 * (`state_deferred`: the Master System and the Game Gear, whose runtime keeps its own quick file and ignores a path it is given)
 * writes its own file as it is and refuses a packed one, which it could only read as its own quick file (the save menu's review,
 * S3): no kit writes one for it, and a packed file that reaches it is never taken for another state. */
static bool rrhk_state_file(const RrhkMachine *m, const wchar_t *path, bool load) {
    static wchar_t raw[PACK_PATH];
    if (!pack_raw_name(raw, sizeof raw / sizeof *raw, path) || (m->state_deferred && !load)) return m->state_file(path, load);
    if (!load) {
        if (!m->state_file(raw, false)) { rr_remove(raw); return false; }
        if (!rr_exists(raw)) return true;            /* saved, and kept its own way: nothing to pack */
        size_t size = 0;
        uint8_t *state = pack_read_file(raw, PACK_STATE_MOST, &size);
        uint8_t *packed = state ? (uint8_t *)malloc(size + size / 8 + 64) : NULL;
        const size_t length = packed ? pack_zlib(state, size, packed) : 0;
        bool ok = false;
        if (length) {
            uint8_t head[PACK_HEAD];
            memcpy(head, pack_magic, 4);
            for (int i = 0; i < 4; ++i) { head[4 + i] = (uint8_t)(1u >> 8 * i); head[8 + i] = (uint8_t)((uint32_t)size >> 8 * i); }
            const void *parts[2] = {head, packed};
            const size_t sizes[2] = {sizeof head, length};
            ok = pack_write_file(path, parts, sizes, 2);
        }
        free(state); free(packed);
        if (ok) { rr_remove(raw); return true; }
        return rr_replace(raw, path) != 0;           /* not packed (no memory): the machine's own file, read as it is */
    }
    size_t length = 0;
    uint8_t *file = pack_read_file(path, PACK_STATE_MOST, &length);
    if (!file || length < PACK_HEAD + 6 || memcmp(file, pack_magic, 4)) { free(file); return m->state_file(path, true); }
    if (m->state_deferred) {
        free(file);
        fprintf(stderr, "[host] states: a packed state given to a machine that reads only its own: refused\n");
        return false;
    }
    const uint32_t version = (uint32_t)file[4] | (uint32_t)file[5] << 8 | (uint32_t)file[6] << 16 | (uint32_t)file[7] << 24;
    const uint32_t size = (uint32_t)file[8] | (uint32_t)file[9] << 8 | (uint32_t)file[10] << 16 | (uint32_t)file[11] << 24;
    const bool possible = size && size <= PACK_STATE_MOST && size <= (uint64_t)(length - PACK_HEAD) * PACK_RATIO_MOST;
    if (version == 1 && size && size <= PACK_STATE_MOST && !possible) ++rrhk_pack_refused;
    uint8_t *state = version == 1 && possible ? (uint8_t *)malloc(size) : NULL;
    bool ok = state && unpack_zlib(file + PACK_HEAD, length - PACK_HEAD, state, size);
    free(file);
    if (ok) {
        const void *parts[1] = {state};
        const size_t sizes[1] = {size};
        ok = pack_write_file(raw, parts, sizes, 1) && m->state_file(raw, true);
        rr_remove(raw);
    }
    free(state);
    return ok;                                       /* damaged or cut: refused, as the machine refuses its own */
}
