/* Screenshots (a player's request, GitHub issue 7, accepted by Arthur on 2 December 2026, docs/HOST_KIT.md D43), included by
 * rrhk_main.c: a key (F10 unless the player moved it) or a pad button writes the picture the machine shows to a PNG file, in the
 * « Retro-Recomp » folder of the system's Pictures folder, named after the game and the time.
 *
 * G7 (Arthur, 6 December 2026): the picture is the one the player sees: the game's area of the window, at its size on the screen, with the
 * filter or look of F3 and its style, read back from the frame (rrhk_shot_grab, called by rrhk_present_picture) before the reticle, the
 * menus, the notices and a gun's border are drawn over it; the black bands beside it are left out.
 * The exact way stays (the owner's rule 13): the machine's own picture (shot_copy_raw), with no filter or look; a picture whose pixels are
 * half as wide as tall (an Amiga's, a 640-dot PlayStation mode) has its rows repeated, a whole number of times, and one whose lines are half
 * as tall its columns; nothing is interpolated; past SHOT_REPEATED_MAX pixels nothing is repeated. It is taken when the frame cannot be
 * read back, or always in a build with RRHK_SHOT_RAW defined. Either copy is made in the frame loop. The frame loop only copies it; a thread of its own compresses and writes
 * it, one at a time. RETRORECOMP_HOST_PICTURES names another folder (the self-tests); without it nothing is taken in a hidden-window test run. The PNG and its deflate (fixed codes) are
 * written here, so that no library joins the games. Original RetroRecomp code: MIT. */
#include <time.h>

#define SHOT_REPEATED_MAX (3840 * 2160)
#define SHOT_READ_MAX (7680 * 4320)     /* the largest game area read back (8K) */
#define SHOT_WAITS 30                   /* iterations without a frame shown (fast forward shows one in eight) before the exact copy */
enum { SHOT_IDLE, SHOT_WRITING, SHOT_SAVED, SHOT_FAILED };
static struct {
    bool wanted;
    SDL_atomic_t state;
    SDL_Thread *thread;
    uint8_t *rgb;                    /* the copied picture, 3 bytes a pixel, one spare byte at each row's start for its PNG filter */
    bool grabbed, read_failed;       /* G7: the frame's game area is in rgb; the read-back failed (the exact copy then) */
    int waits;                       /* iterations since the press with no frame shown */
    int w, h;
    wchar_t folder[1024], name[200];
} shot;

/* ---- deflate with the fixed codes: what a game's picture needs, and short ---- */
typedef struct { uint8_t *out; size_t at; uint32_t bits; int count; } ShotBits;
static void put_bits(ShotBits *b, uint32_t value, int count) {
    b->bits |= value << b->count; b->count += count;
    while (b->count >= 8) { b->out[b->at++] = (uint8_t)b->bits; b->bits >>= 8; b->count -= 8; }
}
/* Huffman codes go most significant bit first. */
static void put_code(ShotBits *b, uint32_t code, int count) {
    uint32_t turned = 0;
    for (int i = 0; i < count; ++i) turned |= (code >> i & 1u) << (count - 1 - i);
    put_bits(b, turned, count);
}
static void put_symbol(ShotBits *b, int symbol) {
    if (symbol < 144) put_code(b, 0x30u + (uint32_t)symbol, 8);
    else if (symbol < 256) put_code(b, 0x190u + (uint32_t)(symbol - 144), 9);
    else if (symbol < 280) put_code(b, (uint32_t)(symbol - 256), 7);
    else put_code(b, 0xC0u + (uint32_t)(symbol - 280), 8);
}
static void put_match(ShotBits *b, int length, int distance) {
    static const uint16_t lengths[30] = {3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258, 259};
    static const uint8_t length_bits[29] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
    static const uint16_t distances[31] = {1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145,
                                           8193, 12289, 16385, 24577, 32769};
    int l = 0, d = 0;
    while (length >= lengths[l + 1]) ++l;
    put_symbol(b, 257 + l);
    if (length_bits[l]) put_bits(b, (uint32_t)(length - lengths[l]), length_bits[l]);
    while (distance >= distances[d + 1]) ++d;
    put_code(b, (uint32_t)d, 5);
    if (d >= 4) put_bits(b, (uint32_t)(distance - distances[d]), d / 2 - 1);
}
/* A zlib stream of `size` bytes into `out`, which holds size * 9 / 8 + 64. Returns its length, 0 without memory. */
static size_t shot_zlib(const uint8_t *in, size_t size, uint8_t *out) {
    enum { WINDOW = 32768, HASH = 32768, CHAIN = 24, LONGEST = 258 };
    int32_t *head = (int32_t *)malloc((HASH + WINDOW) * sizeof *head), *before;
    if (!head) return 0;
    before = head + HASH;
    for (int i = 0; i < HASH; ++i) head[i] = -1;
    ShotBits b = {out, 2, 0, 0};
    out[0] = 0x78; out[1] = 0x01;
    put_bits(&b, 1, 1); put_bits(&b, 1, 2);      /* the last block, fixed codes */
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
        if (best >= 3) put_match(&b, (int)best, (int)(at - from)); else put_symbol(&b, in[at]);
        for (size_t i = 0; i < taken; ++i, ++at) if (at + 3 <= size) {
            const uint32_t key = ((uint32_t)in[at] << 10 ^ (uint32_t)in[at + 1] << 5 ^ in[at + 2]) & (HASH - 1);
            before[at & (WINDOW - 1)] = head[key]; head[key] = (int32_t)at;
        }
    }
    put_symbol(&b, 256);
    if (b.count) put_bits(&b, 0, 8 - b.count);
    free(head);
    uint32_t low = 1, high = 0;
    for (size_t i = 0; i < size; ++i) { low = (low + in[i]) % 65521; high = (high + low) % 65521; }
    const uint32_t sum = high << 16 | low;
    for (int i = 3; i >= 0; --i) out[b.at++] = (uint8_t)(sum >> 8 * i);
    return b.at;
}

static void shot_chunk(FILE *file, const char *kind, const uint8_t *data, uint32_t size, bool *ok) {
    uint32_t crc = 0xFFFFFFFFu;
    uint8_t word[4];
    for (int part = 0; part < 2; ++part) for (uint32_t i = 0; i < (part ? size : 4u); ++i) {
        crc ^= part ? data[i] : (uint8_t)kind[i];
        for (int k = 0; k < 8; ++k) crc = crc >> 1 ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    crc = ~crc;
    for (int i = 0; i < 4; ++i) word[i] = (uint8_t)(size >> (24 - 8 * i));
    *ok = fwrite(word, 1, 4, file) == 4 && fwrite(kind, 1, 4, file) == 4 && (!size || fwrite(data, 1, size, file) == size) && *ok;
    for (int i = 0; i < 4; ++i) word[i] = (uint8_t)(crc >> (24 - 8 * i));
    *ok = fwrite(word, 1, 4, file) == 4 && *ok;
}
/* The rows are w * 3 + 1 bytes: each starts with its filter, 2 (the difference with the row above, which flat and repeated pictures like), and is turned
 * into it from the last row up. */
static bool shot_png(const wchar_t *path, uint8_t *rows, int w, int h) {
    const size_t pitch = (size_t)w * 3 + 1, size = pitch * (size_t)h;
    uint8_t *packed = (uint8_t *)malloc(size + size / 8 + 64);
    if (!packed) return false;
    for (int y = h - 1; y >= 0; --y) {
        uint8_t *row = rows + (size_t)y * pitch;
        row[0] = 2;
        if (y) for (size_t x = 1; x < pitch; ++x) row[x] = (uint8_t)(row[x] - row[x - pitch]);
    }
    const size_t length = shot_zlib(rows, size, packed);
    FILE *file = length ? rr_fopen(path, L"wb") : NULL;
    bool ok = file != NULL;
    if (file) {
        static const uint8_t mark[8] = {0x89, 'P', 'N', 'G', 13, 10, 26, 10};
        uint8_t header[13] = {(uint8_t)(w >> 24), (uint8_t)(w >> 16), (uint8_t)(w >> 8), (uint8_t)w, (uint8_t)(h >> 24), (uint8_t)(h >> 16), (uint8_t)(h >> 8), (uint8_t)h, 8, 2, 0, 0, 0};
        ok = fwrite(mark, 1, 8, file) == 8;
        shot_chunk(file, "IHDR", header, 13, &ok);
        shot_chunk(file, "IDAT", packed, (uint32_t)length, &ok);
        shot_chunk(file, "IEND", NULL, 0, &ok);
        ok = fclose(file) == 0 && ok;
        if (!ok) rr_remove(path);
    }
    free(packed);
    return ok;
}

/* ---- where ---- */
#ifdef _WIN32
__declspec(dllimport) HRESULT WINAPI SHGetFolderPathW(HWND, int, HANDLE, DWORD, LPWSTR);      /* shell32, which SDL links already */
static bool pictures_folder(wchar_t *out, size_t cap) {
    wchar_t path[MAX_PATH];
    return SHGetFolderPathW(NULL, 0x8027 /* CSIDL_MYPICTURES, created when missing */, NULL, 0, path) == S_OK && !rr_wide_copy(out, cap, path);
}
#else
/* The desktop's own setting (user-dirs.dirs), else ~/Pictures. The home folder itself means « no such folder »: the file goes there, and no
 * ~/Pictures is made for a player who has none on purpose. */
static bool pictures_folder(wchar_t *out, size_t cap) {
    const char *home = getenv("HOME"), *config = getenv("XDG_CONFIG_HOME");
    char path[1024], line[1024], found[1024] = "";
    if (!home || home[0] != '/') return false;
    if (config && config[0] == '/') snprintf(path, sizeof path, "%s/user-dirs.dirs", config);
    else snprintf(path, sizeof path, "%s/.config/user-dirs.dirs", home);
    FILE *file = fopen(path, "r");
    while (file && fgets(line, sizeof line, file)) {
        char *value = strstr(line, "XDG_PICTURES_DIR=\""), *end;
        if (!value || value != line) continue;
        value += 18;
        if (!(end = strchr(value, '"'))) continue;
        *end = 0;
        if (!strcmp(value, "$HOME") || !strcmp(value, "$HOME/")) snprintf(found, sizeof found, "%s", home);
        else if (!strncmp(value, "$HOME/", 6)) snprintf(found, sizeof found, "%s/%s", home, value + 6);
        else if (value[0] == '/') snprintf(found, sizeof found, "%s", value);
    }
    if (file) fclose(file);
    if (!found[0]) snprintf(found, sizeof found, "%s/Pictures", home);
    return rr_from_utf8(found, out, cap) && (rr_exists(out) || rr_mkdir(out));
}
#endif

/* « <game> 2026-12-03 01-23-45 »: the title without the characters a file name cannot hold. */
static void shot_name(const char *title, wchar_t *out, size_t cap) {
    wchar_t wide[160], date[32];
    size_t n = 0;
    const time_t now = time(NULL);
    const struct tm *at = localtime(&now);
    if (!title || !rr_from_utf8(title, wide, 160)) wide[0] = 0;
    for (const wchar_t *c = wide; *c && n < 100; ++c) out[n++] = *c < 32 || *c == 127 || wcschr(L"/\\:*?\"<>|", *c) ? L'_' : *c;
    while (n && (out[n - 1] == L' ' || out[n - 1] == L'.')) --n;
    out[n] = 0;
    if (!n) rr_wide_copy(out, cap, L"Retro-Recomp");
    if (at) swprintf(date, 32, L" %04d-%02d-%02d %02d-%02d-%02d", at->tm_year + 1900, at->tm_mon + 1, at->tm_mday, at->tm_hour, at->tm_min, at->tm_sec);
    else date[0] = 0;
    rr_wide_append(out, cap, date);
}

static int SDLCALL shot_write(void *unused) {
    (void)unused;
    wchar_t path[1400];
    bool ok = rr_exists(shot.folder) || rr_mkdir(shot.folder);
    for (int turn = 1; ok && turn < 100; ++turn) {      /* two in the same second: « ... (2) » */
        if (turn == 1) swprintf(path, 1400, L"%ls" RR_SLASH_W L"%ls.png", shot.folder, shot.name);
        else swprintf(path, 1400, L"%ls" RR_SLASH_W L"%ls (%d).png", shot.folder, shot.name, turn);
        if (!rr_exists(path)) break;
    }
    ok = ok && shot_png(path, shot.rgb, shot.w, shot.h);
    SDL_AtomicSet(&shot.state, ok ? SHOT_SAVED : SHOT_FAILED);
    return 0;
}

/* Whether a shot may be taken now: none in a hidden-window test run without RETRORECOMP_HOST_PICTURES, one written at a time. */
static bool shot_allowed(const RrhkRun *r) {
    const char *test_folder = getenv("RETRORECOMP_HOST_PICTURES");
    if (test_folder && !test_folder[0]) test_folder = NULL;
    return !(r->test_frames && !test_folder) && SDL_AtomicGet(&shot.state) == SHOT_IDLE;
}

/* G7: the game's area of the frame just drawn, as the player sees it (rrhk_present_picture, before the reticle and the menus). */
void rrhk_shot_grab(const RrhkRun *r, SDL_Renderer *ren, const SDL_Rect *dst) {
#ifdef RRHK_SHOT_RAW
    (void)r; (void)ren; (void)dst;
#else
    if (!shot.wanted || shot.grabbed || shot.read_failed || shot.rgb || !shot_allowed(r)) return;
    int ow = 0, oh = 0;
    SDL_Rect area;
    if (SDL_GetRendererOutputSize(ren, &ow, &oh) != 0) { shot.read_failed = true; return; }
    const SDL_Rect whole = {0, 0, ow, oh};
    if (!SDL_IntersectRect(dst, &whole, &area) || (int64_t)area.w * area.h > SHOT_READ_MAX) { shot.read_failed = true; return; }
    const size_t line = (size_t)area.w * 3 + 1;
    uint8_t *rgb = (uint8_t *)calloc(line, (size_t)area.h);
    if (!rgb || SDL_RenderReadPixels(ren, &area, SDL_PIXELFORMAT_RGB24, rgb + 1, (int)line) != 0) {
        free(rgb); shot.read_failed = true;
        return;
    }
    shot.rgb = rgb; shot.w = area.w; shot.h = area.h; shot.grabbed = true;
#endif
}

/* The exact way: the machine's own picture, its rows or columns repeated when its pixels are far from square. */
static bool shot_copy_raw(RrhkRun *r) {
    const RrhkMachine *m = r->machine;
    const uint32_t *pixels = m->pixels();
    const int w = m->visible_width(), h = m->visible_height(), pitch = m->pixel_pitch ? m->pixel_pitch() : m->max_width;
    const double squash = w > 0 && h > 0 && rrhk_picture_shape() > 0.0 ? (double)w / h / rrhk_picture_shape() : 1.0;
    int rows = squash >= 1.5 ? SDL_min((int)(squash + 0.5), 4) : 1, columns = squash <= 1.0 / 1.5 ? SDL_min((int)(1.0 / squash + 0.5), 4) : 1;
    if ((int64_t)w * columns * h * rows > SHOT_REPEATED_MAX) rows = columns = 1;
    const size_t line = (size_t)w * columns * 3 + 1;
    if (!pixels || w <= 0 || h <= 0 || !(shot.rgb = (uint8_t *)malloc(line * h * rows))) return false;
    for (int y = 0; y < h; ++y) {
        const uint32_t *in = pixels + (size_t)y * pitch;
        uint8_t *first = shot.rgb + (size_t)y * rows * line, *out = first + 1;
        for (int x = 0; x < w; ++x) for (int c = 0; c < columns; ++c, out += 3) {
            out[0] = (uint8_t)(in[x] >> 16); out[1] = (uint8_t)(in[x] >> 8); out[2] = (uint8_t)in[x];
        }
        for (int c = 1; c < rows; ++c) memcpy(first + line * c, first, line);
    }
    shot.w = w * columns; shot.h = h * rows;
    return true;
}

/* At the end of an iteration: the copy of the picture when one was asked for, and the outcome of the one being written. */
static void shot_step(RrhkRun *r) {
    const int state = SDL_AtomicGet(&shot.state);
    if (state == SHOT_SAVED || state == SHOT_FAILED) {
        SDL_WaitThread(shot.thread, NULL);
        shot.thread = NULL;
        free(shot.rgb); shot.rgb = NULL;
        SDL_AtomicSet(&shot.state, SHOT_IDLE);
        rrhk_notice(rr_tr(state == SHOT_SAVED ? "Screenshot saved in Pictures" : "Screenshot not saved"), 2200);
    }
    if (!shot.wanted) return;
    if (!shot_allowed(r)) { shot.wanted = shot.grabbed = shot.read_failed = false; shot.waits = 0; return; }
#ifndef RRHK_SHOT_RAW
    if (!shot.grabbed && !shot.read_failed && ++shot.waits < SHOT_WAITS) return;      /* G7: the next frame shown */
#endif
    const bool grabbed = shot.grabbed, failed = shot.read_failed;
    shot.wanted = shot.grabbed = shot.read_failed = false; shot.waits = 0;
#ifndef RRHK_SHOT_RAW
    if (!grabbed)      /* the exact way instead of the picture as seen (G7): said in the log */
        fprintf(stderr, "[host] screenshot: %s; the machine's own picture is saved instead\n",
                failed ? "the frame could not be read back" : "no frame was shown");
#else
    (void)failed;
#endif
    if (!grabbed && !shot_copy_raw(r)) {
        rrhk_notice(rr_tr("Screenshot not saved"), 2200);
        return;
    }
    const char *test_folder = getenv("RETRORECOMP_HOST_PICTURES");
    if (test_folder && !test_folder[0]) test_folder = NULL;
    shot_name(r->title, shot.name, 200);
    const bool folder = test_folder ? rr_from_utf8(test_folder, shot.folder, 1024) != 0 : pictures_folder(shot.folder, 1000);
    if (folder && !rr_wide_append(shot.folder, 1024, RR_SLASH_W L"Retro-Recomp")) {
        SDL_AtomicSet(&shot.state, SHOT_WRITING);
        if ((shot.thread = SDL_CreateThread(shot_write, "screenshot", NULL)) != NULL) return;
        SDL_AtomicSet(&shot.state, SHOT_IDLE);
    }
    free(shot.rgb); shot.rgb = NULL;
    rrhk_notice(rr_tr("Screenshot not saved"), 2200);
}
/* The window closes: a picture being written is finished first (a fraction of a second). */
static void shot_close(void) {
    if (shot.thread) SDL_WaitThread(shot.thread, NULL);
    free(shot.rgb);
    memset(&shot, 0, sizeof shot);
}
