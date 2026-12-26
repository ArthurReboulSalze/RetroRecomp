/* The bundle's launcher (« Coffret », EN « Bundle »; retrorecomp/bundle_format.py, docs/BUNDLES.md). MIT, Retro-Recomp.
 *
 * A bundle is this program followed by the games' own executables, stored byte for byte, their covers (small BMP pictures, in
 * the games' order, optional), a manifest (JSON, schema 2) and a 64-byte footer: SHA-256 of the manifest, u64 offset, u64
 * bytes, u32 games, u32 version (1), "RRBUNDL1". The launcher has no window of its own. It reads its own file, chooses a game
 * (--bundle-game <id>, else the last game played, else the first), writes that game once into
 * datas/bundles/<folder>/<its file name> beside the bundle (checked against its SHA-256: a copy that differs is written
 * again), each cover into covers/<id>.bmp there, and starts the game with these variables:
 *
 *   RETRO_RECOMP_HOME         the bundle's folder: the game uses its `datas` (settings, profiles, saves, quick states) instead
 *                             of the one beside its own copy, so its saves are those of the same game converted alone;
 *   RETRO_RECOMP_BUNDLE       the menu file this program writes in that folder: "RRBUNDLE-MENU 1", the bundle's name, then one
 *                             line per game, "<id>\t<title>" (UTF-8);
 *   RETRO_RECOMP_BUNDLE_GAME  the running game's id (its dump's SHA-256);
 *   RETRO_RECOMP_BUNDLE_START "1" on the first game of a start without --bundle-game: the kit opens its screen of covers;
 *   RETRO_RECOMP_BUNDLE_RAISE "1" on a game started after a switch: the kit brings its window to the front once;
 *   RETRO_RECOMP_BUNDLE_LAUNCHER  this program's process id: on Windows the game ending for a switch lets it bring the next
 *                             game's window to the front (AllowSetForegroundWindow), and it lets the game it starts do so.
 *
 * The host kit's screen of covers (F2's « Switch game » tile, or at the start) writes the chosen id to "<menu file>.choice"
 * and ends the game the normal way (Quit); this program waits for the game, reads the choice and starts that game. No choice:
 * it exits with the game's exit code.
 * Every other argument goes to the game, unchanged (--headless and the replay options compare a stored game with its single
 * executable). --bundle-check checks the manifest, the launcher and every stored game, prints one line per game, and starts
 * nothing. Exit codes of its own: 90 not a bundle or a damaged one, 91 a stored game damaged, 92 a game cannot be written
 * or started, 93 a bad option, 94 this bundle is open already (one launcher per bundle folder: a second start goes away quietly).
 * A game may end with any of these codes too: a caller that must tell them apart reads the launcher's stderr line.
 */
#ifndef _WIN32
#define _POSIX_C_SOURCE 200809L        /* readlink, fseeko, setenv in strict C11 */
#define _FILE_OFFSET_BITS 64           /* a bundle larger than 2 GiB (discs, step 3) */
#endif
#ifdef _WIN32
#ifndef UNICODE
#define UNICODE
#endif
#include <windows.h>
#include <shellapi.h>
#else
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <signal.h>
#include <sys/wait.h>
#ifdef __linux__
#include <sys/prctl.h>
#endif
#include <unistd.h>
#endif
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BUNDLE_MAGIC "RRBUNDL1"
#define FOOTER_BYTES 64
#define FOOTER_VERSION 1u
#define MAX_MANIFEST (4u << 20)
#define MAX_GAMES 256
#define MENU_HEADER "RRBUNDLE-MENU 1"
#define FOREGROUND_MS 5000              /* most time a new game takes to its first call to the window system */
#define EXIT_NOT_BUNDLE 90
#define EXIT_DAMAGED 91
#define EXIT_START 92
#define EXIT_OPTION 93
#define EXIT_ALREADY 94

/* ---- SHA-256 (FIPS 180-4) ------------------------------------------------------------------------------------------- */
typedef struct { uint32_t h[8]; uint64_t length; unsigned char block[64]; size_t used; } Sha256;
static const uint32_t K[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,
    0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,
    0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,
    0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
#define ROR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))
static void sha_block(Sha256 *s, const unsigned char *p) {
    uint32_t w[64], a, b, c, d, e, f, g, h;
    for (int i = 0; i < 16; ++i) w[i] = (uint32_t)p[4*i] << 24 | (uint32_t)p[4*i+1] << 16 | (uint32_t)p[4*i+2] << 8 | p[4*i+3];
    for (int i = 16; i < 64; ++i) {
        uint32_t s0 = ROR(w[i-15], 7) ^ ROR(w[i-15], 18) ^ (w[i-15] >> 3), s1 = ROR(w[i-2], 17) ^ ROR(w[i-2], 19) ^ (w[i-2] >> 10);
        w[i] = w[i-16] + s0 + w[i-7] + s1;
    }
    a = s->h[0]; b = s->h[1]; c = s->h[2]; d = s->h[3]; e = s->h[4]; f = s->h[5]; g = s->h[6]; h = s->h[7];
    for (int i = 0; i < 64; ++i) {
        uint32_t t1 = h + (ROR(e, 6) ^ ROR(e, 11) ^ ROR(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i];
        uint32_t t2 = (ROR(a, 2) ^ ROR(a, 13) ^ ROR(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
        h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    s->h[0] += a; s->h[1] += b; s->h[2] += c; s->h[3] += d; s->h[4] += e; s->h[5] += f; s->h[6] += g; s->h[7] += h;
}
static void sha_init(Sha256 *s) {
    static const uint32_t start[8] = {0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    memcpy(s->h, start, sizeof start); s->length = 0; s->used = 0;
}
static void sha_update(Sha256 *s, const void *data, size_t n) {
    const unsigned char *p = (const unsigned char *)data;
    s->length += n;
    while (n) {
        size_t take = 64 - s->used < n ? 64 - s->used : n;
        memcpy(s->block + s->used, p, take); s->used += take; p += take; n -= take;
        if (s->used == 64) { sha_block(s, s->block); s->used = 0; }
    }
}
static void sha_hex(Sha256 *s, char out[65]) {
    const uint64_t bits = s->length * 8;
    unsigned char pad = 0x80, zero = 0, size[8];
    sha_update(s, &pad, 1);
    while (s->used != 56) sha_update(s, &zero, 1);
    for (int i = 0; i < 8; ++i) size[i] = (unsigned char)(bits >> (56 - 8 * i));
    sha_update(s, size, 8);
    for (int i = 0; i < 32; ++i) snprintf(out + 2 * i, 3, "%02x", (unsigned)(s->h[i / 4] >> (24 - 8 * (i % 4))) & 0xFFu);
    out[64] = 0;
}

/* ---- A strict, small JSON reader (the manifest is the converter's own compact JSON) ----------------------------------- */
enum { J_NULL, J_FALSE, J_TRUE, J_NUM, J_STR, J_ARR, J_OBJ };
typedef struct { unsigned char type, integer; int child, next; char *key, *str; long long num; } JNode;
typedef struct { char *p, *end; JNode *nodes; int count, cap, depth; } JParser;

static int jnew(JParser *j, int type) {
    if (j->count == j->cap) {
        int cap = j->cap ? j->cap * 2 : 256;
        JNode *grown = (JNode *)realloc(j->nodes, (size_t)cap * sizeof *grown);
        if (!grown) return -1;
        j->nodes = grown; j->cap = cap;
    }
    memset(&j->nodes[j->count], 0, sizeof *j->nodes);
    j->nodes[j->count].type = (unsigned char)type; j->nodes[j->count].child = j->nodes[j->count].next = -1;
    return j->count++;
}
static void jspace(JParser *j) { while (j->p < j->end && (*j->p == ' ' || *j->p == '\t' || *j->p == '\n' || *j->p == '\r')) ++j->p; }
static int jhex(const char *p) {
    int v = 0;
    for (int i = 0; i < 4; ++i) {
        char c = p[i]; v <<= 4;
        if (c >= '0' && c <= '9') v |= c - '0'; else if (c >= 'a' && c <= 'f') v |= c - 'a' + 10; else if (c >= 'A' && c <= 'F') v |= c - 'A' + 10; else return -1;
    }
    return v;
}
/* A string, decoded in place (the decoded text is never longer than its JSON form); NULL when it is not one. */
static char *jstring(JParser *j) {
    if (j->p >= j->end || *j->p != '"') return NULL;
    char *out = ++j->p, *start = out;
    while (j->p < j->end && *j->p != '"') {
        unsigned char c = (unsigned char)*j->p;
        if (c < 0x20) return NULL;
        if (c != '\\') { *out++ = *j->p++; continue; }
        if (++j->p >= j->end) return NULL;
        char e = *j->p++;
        if (e == '"' || e == '\\' || e == '/') *out++ = e;
        else if (e == 'b') *out++ = '\b'; else if (e == 'f') *out++ = '\f'; else if (e == 'n') *out++ = '\n';
        else if (e == 'r') *out++ = '\r'; else if (e == 't') *out++ = '\t';
        else if (e == 'u') {
            if (j->end - j->p < 4) return NULL;
            long cp = jhex(j->p); j->p += 4;
            if (cp < 0) return NULL;
            if (cp >= 0xD800 && cp <= 0xDBFF) {
                if (j->end - j->p < 6 || j->p[0] != '\\' || j->p[1] != 'u') return NULL;
                long low = jhex(j->p + 2); j->p += 6;
                if (low < 0xDC00 || low > 0xDFFF) return NULL;
                cp = 0x10000 + ((cp - 0xD800) << 10) + (low - 0xDC00);
            } else if (cp >= 0xDC00 && cp <= 0xDFFF) return NULL;
            if (cp == 0) return NULL;                                 /* no NUL inside a C string */
            if (cp < 0x80) *out++ = (char)cp;
            else if (cp < 0x800) { *out++ = (char)(0xC0 | cp >> 6); *out++ = (char)(0x80 | (cp & 0x3F)); }
            else if (cp < 0x10000) { *out++ = (char)(0xE0 | cp >> 12); *out++ = (char)(0x80 | (cp >> 6 & 0x3F)); *out++ = (char)(0x80 | (cp & 0x3F)); }
            else { *out++ = (char)(0xF0 | cp >> 18); *out++ = (char)(0x80 | (cp >> 12 & 0x3F)); *out++ = (char)(0x80 | (cp >> 6 & 0x3F)); *out++ = (char)(0x80 | (cp & 0x3F)); }
        } else return NULL;
    }
    if (j->p >= j->end) return NULL;
    ++j->p;                                                           /* the closing quote: out is at or before it */
    *out = 0;
    return start;
}
static int jvalue(JParser *j);
static int jcontainer(JParser *j, int type) {
    int node = jnew(j, type), last = -1;
    if (node < 0 || ++j->depth > 64) return -1;
    ++j->p; jspace(j);
    const char close = type == J_OBJ ? '}' : ']';
    if (j->p < j->end && *j->p == close) { ++j->p; --j->depth; return node; }
    for (;;) {
        char *key = NULL;
        jspace(j);
        if (type == J_OBJ) {
            if (!(key = jstring(j))) return -1;
            jspace(j);
            if (j->p >= j->end || *j->p++ != ':') return -1;
        }
        int child = jvalue(j);
        if (child < 0) return -1;
        j->nodes[child].key = key;
        if (last < 0) j->nodes[node].child = child; else j->nodes[last].next = child;
        last = child;
        jspace(j);
        if (j->p < j->end && *j->p == ',') { ++j->p; continue; }
        if (j->p < j->end && *j->p == close) { ++j->p; break; }
        return -1;
    }
    --j->depth;
    return node;
}
static int jvalue(JParser *j) {
    jspace(j);
    if (j->p >= j->end) return -1;
    const char c = *j->p;
    if (c == '{') return jcontainer(j, J_OBJ);
    if (c == '[') return jcontainer(j, J_ARR);
    if (c == '"') { int node = jnew(j, J_STR); char *s = node < 0 ? NULL : jstring(j); if (!s) return -1; j->nodes[node].str = s; return node; }
    if (j->end - j->p >= 4 && !memcmp(j->p, "true", 4)) { j->p += 4; return jnew(j, J_TRUE); }
    if (j->end - j->p >= 5 && !memcmp(j->p, "false", 5)) { j->p += 5; return jnew(j, J_FALSE); }
    if (j->end - j->p >= 4 && !memcmp(j->p, "null", 4)) { j->p += 4; return jnew(j, J_NULL); }
    if (c == '-' || (c >= '0' && c <= '9')) {
        char *start = j->p; int integer = 1;
        while (j->p < j->end && strchr("+-0123456789.eE", *j->p)) { if (strchr(".eE", *j->p)) integer = 0; ++j->p; }
        int node = jnew(j, J_NUM);
        if (node < 0 || j->p - start > 30) return -1;
        char text[32]; memcpy(text, start, (size_t)(j->p - start)); text[j->p - start] = 0;
        char *stop; errno = 0;
        j->nodes[node].integer = (unsigned char)integer;
        if (integer) { j->nodes[node].num = strtoll(text, &stop, 10); if (*stop || errno) return -1; }
        else { (void)strtod(text, &stop); if (*stop) return -1; }
        return node;
    }
    return -1;
}
static const JNode *jget(const JParser *j, const JNode *object, const char *key) {
    if (!object || object->type != J_OBJ) return NULL;
    for (int c = object->child; c >= 0; c = j->nodes[c].next) if (!strcmp(j->nodes[c].key, key)) return &j->nodes[c];
    return NULL;
}
static const char *jtext(const JParser *j, const JNode *object, const char *key) {
    const JNode *n = jget(j, object, key);
    return n && n->type == J_STR ? n->str : NULL;
}
static int jint(const JParser *j, const JNode *object, const char *key, long long *out) {
    const JNode *n = jget(j, object, key);
    if (!n || n->type != J_NUM || !n->integer || n->num < 0) return 0;
    *out = n->num; return 1;
}

/* ---- The manifest ---------------------------------------------------------------------------------------------------- */
typedef struct { const char *id, *title, *executable, *sha256, *cover_sha; uint64_t offset, bytes, cover_offset, cover_bytes; } Game;
#define MAX_COVER (256u << 10)
typedef struct { const char *name, *folder; Game games[MAX_GAMES]; int count; uint64_t launcher_bytes; const char *launcher_sha; } Manifest;

static int is_hex64(const char *s) {
    if (!s || strlen(s) != 64) return 0;
    for (const char *p = s; *p; ++p) if (!((*p >= '0' && *p <= '9') || (*p >= 'a' && *p <= 'f'))) return 0;
    return 1;
}
static int folder_ok(const char *s) {
    size_t n = s ? strlen(s) : 0;
    if (!n || n > 64) return 0;
    for (size_t i = 0; i < n; ++i) {
        char c = s[i];
        int ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || (i && (c == '.' || c == '_' || c == '-'));
        if (!ok) return 0;
    }
    return 1;
}
/* A stored game's file name (bundle_format.executable_name_ok): at most 200 bytes of UTF-8, no folder, no character Windows
 * refuses, and none of the names the bundle's folder keeps for itself (bundle_format.RESERVED, nor a staging ".part"). */
static int name_ok(const char *s) {
    static const char *const reserved[] = {"menu.txt", "menu.txt.choice", "last.txt", "bundle.json", "reports", "launcher.lock", "covers"};
    char lower[256];
    size_t n = s ? strlen(s) : 0;
    if (!n || n > 200 || !strcmp(s, ".") || !strcmp(s, "..") || s[n - 1] == ' ' || s[n - 1] == '.') return 0;
    for (size_t i = 0; i <= n; ++i) {
        const char c = s[i];
        if (i < n && ((unsigned char)c < 0x20 || strchr("\\/:*?\"<>|", c))) return 0;
        lower[i] = c >= 'A' && c <= 'Z' ? (char)(c + 32) : c;
    }
    for (size_t r = 0; r < sizeof reserved / sizeof *reserved; ++r) if (!strcmp(lower, reserved[r])) return 0;
    return !(n >= 5 && !strcmp(lower + n - 5, ".part"));
}
static int title_ok(const char *s) {
    size_t n = s ? strlen(s) : 0;
    if (!n || n > 200 * 4) return 0;
    for (const char *p = s; *p; ++p) if (*p == '\t' || *p == '\r' || *p == '\n') return 0;
    return 1;
}
static int same_name(const char *a, const char *b) {           /* file names compare without case (ASCII), as Windows does */
    for (; *a && *b; ++a, ++b) {
        char x = *a >= 'A' && *a <= 'Z' ? (char)(*a + 32) : *a, y = *b >= 'A' && *b <= 'Z' ? (char)(*b + 32) : *b;
        if (x != y) return 0;
    }
    return *a == *b;
}
/* The manifest's games and their covers, checked as bundle_format.check_manifest checks them; 0 when it is not a bundle of schema 2. */
static int load_manifest(JParser *j, uint64_t manifest_offset, uint32_t count, Manifest *m) {
    memset(m, 0, sizeof *m);
    if (jvalue(j) != 0) return 0;
    jspace(j);
    if (j->p != j->end) return 0;
    const JNode *root = &j->nodes[0];
    long long schema, launcher_bytes;
    const char *kind = jtext(j, root, "kind");
    if (!jint(j, root, "schema", &schema) || schema != 2 || !kind || strcmp(kind, "retro-recomp-bundle")) return 0;
    m->name = jtext(j, root, "name"); m->folder = jtext(j, root, "folder");
    if (!title_ok(m->name) || !folder_ok(m->folder)) return 0;
    const JNode *launcher = jget(j, root, "launcher"), *games = jget(j, root, "games");
    if (!jint(j, launcher, "bytes", &launcher_bytes) || launcher_bytes <= 0) return 0;
    m->launcher_bytes = (uint64_t)launcher_bytes; m->launcher_sha = jtext(j, launcher, "sha256");
    if (!is_hex64(m->launcher_sha) || !games || games->type != J_ARR) return 0;
    uint64_t position = m->launcher_bytes;
    for (int c = games->child; c >= 0; c = j->nodes[c].next) {
        const JNode *g = &j->nodes[c];
        long long offset, bytes;
        if (m->count == MAX_GAMES || g->type != J_OBJ || !jint(j, g, "offset", &offset) || !jint(j, g, "bytes", &bytes) || bytes <= 0) return 0;
        Game *game = &m->games[m->count];
        game->id = jtext(j, g, "id"); game->title = jtext(j, g, "title"); game->executable = jtext(j, g, "executable");
        game->sha256 = jtext(j, g, "sha256"); game->offset = (uint64_t)offset; game->bytes = (uint64_t)bytes;
        if (!is_hex64(game->id) || !is_hex64(game->sha256) || !title_ok(game->title) || !name_ok(game->executable)) return 0;
        if (game->offset != position) return 0;
        for (int k = 0; k < m->count; ++k)
            if (!strcmp(m->games[k].id, game->id) || same_name(m->games[k].executable, game->executable)) return 0;
        const JNode *cover = jget(j, g, "cover");
        if (cover) {                          /* its place is checked below, after the games */
            long long cover_offset, cover_bytes;
            if (!jint(j, cover, "offset", &cover_offset) || !jint(j, cover, "bytes", &cover_bytes) || cover_bytes <= 0 ||
                    (uint64_t)cover_bytes > MAX_COVER || !is_hex64(jtext(j, cover, "sha256"))) return 0;
            game->cover_offset = (uint64_t)cover_offset; game->cover_bytes = (uint64_t)cover_bytes;
            game->cover_sha = jtext(j, cover, "sha256");
        }
        position = game->offset + game->bytes;
        ++m->count;
    }
    for (int i = 0; i < m->count; ++i) {      /* the covers follow the games, in their order */
        if (!m->games[i].cover_sha) continue;
        if (m->games[i].cover_offset != position) return 0;
        position = m->games[i].cover_offset + m->games[i].cover_bytes;
    }
    return m->count >= 2 && (uint32_t)m->count == count && position == manifest_offset;
}

/* ---- Files, wide on Windows, UTF-8 elsewhere --------------------------------------------------------------------------- */
#ifdef _WIN32
typedef wchar_t PathChar;
#define P(text) L##text
#define PATH_CAP 32768
#define SEP L"\\"
static int to_path(const char *utf8, PathChar *out, size_t cap) { return MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, utf8, -1, out, (int)cap) > 0; }
static FILE *open_file(const PathChar *path, const char *mode) {
    wchar_t wide[8]; MultiByteToWideChar(CP_UTF8, 0, mode, -1, wide, 8); return _wfopen(path, wide);
}
static int path_join(PathChar *out, size_t cap, const PathChar *a, const PathChar *b) {      /* a root ("E:\") keeps one separator */
    const size_t n = wcslen(a);
    return _snwprintf(out, cap, n && a[n - 1] == L'\\' ? L"%ls%ls" : L"%ls\\%ls", a, b) > 0 && wcslen(out) < cap - 1;
}
static int path_suffix(PathChar *out, size_t cap, const PathChar *a, const PathChar *b) { return _snwprintf(out, cap, L"%ls%ls", a, b) > 0 && wcslen(out) < cap - 1; }
static int make_folder(const PathChar *p) { return CreateDirectoryW(p, NULL) || GetLastError() == ERROR_ALREADY_EXISTS; }
static int replace_file(const PathChar *from, const PathChar *to) { return MoveFileExW(from, to, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != 0; }
static void remove_file(const PathChar *p) { DeleteFileW(p); }
static int self_path(PathChar *out, size_t cap) { DWORD n = GetModuleFileNameW(NULL, out, (DWORD)cap); return n && n < cap - 300; }
static PathChar *last_separator(PathChar *p) { return wcsrchr(p, L'\\'); }
#else
typedef char PathChar;
#define P(text) text
#define PATH_CAP 4096
#define SEP "/"
static int to_path(const char *utf8, PathChar *out, size_t cap) { return snprintf(out, cap, "%s", utf8) > 0 && strlen(utf8) < cap; }
static FILE *open_file(const PathChar *path, const char *mode) { return fopen(path, mode); }
static int path_join(PathChar *out, size_t cap, const PathChar *a, const PathChar *b) {      /* the root ("/") keeps one separator */
    const size_t len = strlen(a);
    int n = snprintf(out, cap, len && a[len - 1] == '/' ? "%s%s" : "%s/%s", a, b);
    return n > 0 && (size_t)n < cap;
}
static int path_suffix(PathChar *out, size_t cap, const PathChar *a, const PathChar *b) { int n = snprintf(out, cap, "%s%s", a, b); return n > 0 && (size_t)n < cap; }
static int make_folder(const PathChar *p) { return mkdir(p, 0755) == 0 || errno == EEXIST; }
static int replace_file(const PathChar *from, const PathChar *to) { return rename(from, to) == 0; }
static void remove_file(const PathChar *p) { unlink(p); }
static int self_path(PathChar *out, size_t cap) { ssize_t n = readlink("/proc/self/exe", out, cap - 300); if (n <= 0) return 0; out[n] = 0; return 1; }
static PathChar *last_separator(PathChar *p) { return strrchr(p, '/'); }
#endif

static int quiet;                       /* --headless or --bundle-check: never a message box */
#ifdef _WIN32
static int language;                    /* 0 en, 1 fr, 2 it, 3 es, 4 de: the game menus' five languages (the message box) */
#endif

/* The few sentences this program may show, in the five languages of the game menus. Shown by the system's message box, which has
 * every accent (the ASCII rule is the games' bitmap font's); UTF-8 here. */
static const char *const SAY[][5] = {
    {"This bundle is damaged: convert it again in Retro-Recomp.", "Ce coffret est abîmé : refais-le dans Retro-Recomp.",
     "Questa raccolta è danneggiata: rifalla in Retro-Recomp.", "Esta colección está dañada: vuelve a crearla en Retro-Recomp.",
     "Diese Sammlung ist beschädigt: erstelle sie in Retro-Recomp neu."},
    {"The game could not be written beside the bundle (disk full or read-only folder?).",
     "Le jeu n'a pas pu être écrit à côté du coffret (disque plein ou dossier en lecture seule ?).",
     "Il gioco non è stato scritto accanto alla raccolta (disco pieno o cartella di sola lettura?).",
     "No se pudo escribir el juego junto a la colección (¿disco lleno o carpeta de solo lectura?).",
     "Das Spiel konnte nicht neben die Sammlung geschrieben werden (Datenträger voll oder schreibgeschützt?)."},
    {"The game could not be started.", "Le jeu n'a pas pu démarrer.", "Il gioco non è partito.", "No se pudo iniciar el juego.",
     "Das Spiel konnte nicht gestartet werden."},
};
enum { SAY_DAMAGED, SAY_WRITE, SAY_START };

static int fail(int code, int sentence, const char *detail) {
    fprintf(stderr, "[bundle] %s%s%s\n", SAY[sentence][0], detail ? " " : "", detail ? detail : "");
#ifdef _WIN32
    if (!quiet) {
        wchar_t text[1024], title[64];
        MultiByteToWideChar(CP_UTF8, 0, SAY[sentence][language], -1, text, 1024);
        MultiByteToWideChar(CP_UTF8, 0, "Retro-Recomp", -1, title, 64);
        MessageBoxW(NULL, text, title, MB_OK | MB_ICONWARNING);
    }
#endif
    return code;
}

static int read_at(FILE *f, uint64_t offset, void *out, size_t n) {
#ifdef _WIN32
    if (_fseeki64(f, (long long)offset, SEEK_SET)) return 0;
#else
    if (fseeko(f, (off_t)offset, SEEK_SET)) return 0;
#endif
    return fread(out, 1, n, f) == n;
}
static uint64_t u64le(const unsigned char *p) { uint64_t v = 0; for (int i = 7; i >= 0; --i) v = v << 8 | p[i]; return v; }
static uint32_t u32le(const unsigned char *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }

/* The SHA-256 of `bytes` bytes of `f` from `offset`, optionally copied to `out`. */
static int hash_range(FILE *f, uint64_t offset, uint64_t bytes, FILE *out, char hex[65]) {
    static unsigned char buffer[1 << 16];
    Sha256 s; sha_init(&s);
#ifdef _WIN32
    if (_fseeki64(f, (long long)offset, SEEK_SET)) return 0;
#else
    if (fseeko(f, (off_t)offset, SEEK_SET)) return 0;
#endif
    while (bytes) {
        size_t take = bytes < sizeof buffer ? (size_t)bytes : sizeof buffer;
        if (fread(buffer, 1, take, f) != take) return 0;
        if (out && fwrite(buffer, 1, take, out) != take) return 0;
        sha_update(&s, buffer, take); bytes -= take;
    }
    sha_hex(&s, hex);
    return 1;
}
static int file_matches(const PathChar *path, const Game *game) {
    FILE *f = open_file(path, "rb");
    if (!f) return 0;
    char hex[65];
#ifdef _WIN32
    int sized = !_fseeki64(f, 0, SEEK_END) && (uint64_t)_ftelli64(f) == game->bytes;
#else
    int sized = !fseeko(f, 0, SEEK_END) && (uint64_t)ftello(f) == game->bytes;
#endif
    int same = sized && hash_range(f, 0, game->bytes, NULL, hex) && !strcmp(hex, game->sha256);
    fclose(f);
    return same;
}
static int write_text(const PathChar *path, const char *text) {
    PathChar staged[PATH_CAP];
    if (!path_suffix(staged, PATH_CAP, path, P(".part"))) return 0;
    FILE *f = open_file(staged, "wb");
    if (!f) return 0;
    int ok = fputs(text, f) >= 0;
    ok = fclose(f) == 0 && ok;
    if (!ok || !replace_file(staged, path)) { remove_file(staged); return 0; }
    return 1;
}

static void choose_language(const PathChar *home) {
#ifdef _WIN32
    wchar_t ini[PATH_CAP], code[16];
    LANGID ui = GetUserDefaultUILanguage();
    const int primary = PRIMARYLANGID(ui);
    language = primary == LANG_FRENCH ? 1 : primary == LANG_ITALIAN ? 2 : primary == LANG_SPANISH ? 3 : primary == LANG_GERMAN ? 4 : 0;
    if (_snwprintf(ini, PATH_CAP, L"%ls\\datas\\Retro-Recomp.ini", home) > 0 &&
            GetPrivateProfileStringW(L"Interface", L"language", L"", code, 16, ini)) {
        static const wchar_t *const codes[5] = {L"en", L"fr", L"it", L"es", L"de"};
        for (int i = 0; i < 5; ++i) if (!_wcsicmp(code, codes[i])) language = i;
    }
#else
    (void)home;
#endif
}

/* ---- Starting the game -------------------------------------------------------------------------------------------------- */
#ifdef _WIN32
/* One argument, quoted as the C runtime parses it (backslashes double before a quote). */
static int quote_argument(wchar_t *out, size_t cap, size_t *used, const wchar_t *arg) {
    size_t n = *used;
    const int plain = arg[0] && !wcspbrk(arg, L" \t\n\v\"");
    if (n && n + 1 < cap) out[n++] = L' ';
    if (plain) {
        size_t len = wcslen(arg);
        if (n + len + 1 >= cap) return 0;
        memcpy(out + n, arg, len * sizeof(wchar_t)); n += len;
    } else {
        if (n + 1 >= cap) return 0;
        out[n++] = L'"';
        for (const wchar_t *p = arg;; ++p) {
            size_t slashes = 0;
            while (*p == L'\\') { ++slashes; ++p; }
            size_t repeat = !*p ? slashes * 2 : *p == L'"' ? slashes * 2 + 1 : slashes;
            if (n + repeat + 3 >= cap) return 0;
            for (size_t i = 0; i < repeat; ++i) out[n++] = L'\\';
            if (!*p) break;
            out[n++] = *p;
        }
        out[n++] = L'"';
    }
    out[n] = 0; *used = n;
    return 1;
}
static int run_game(const PathChar *exe, wchar_t **args, int count, int *exit_code) {
    static wchar_t line[32768];
    size_t used = 0;
    line[0] = 0;
    if (!quote_argument(line, 32768, &used, exe)) return 0;
    for (int i = 0; i < count; ++i) if (!quote_argument(line, 32768, &used, args[i])) return 0;
    STARTUPINFOW si; PROCESS_INFORMATION pi;
    memset(&si, 0, sizeof si); si.cb = sizeof si;
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdInput = GetStdHandle(STD_INPUT_HANDLE); si.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE); si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    /* The game ends with this program (a Stop from the converter closes both): a job that kills its processes when closed. A
     * machine that starts itself again as a new process and ends the first one (the Amiga, the Atari ST, a Neo Geo changing
     * mode: rrhk_start_again) stays in the job, and the game is over only when the job has no process left: its port
     * says so (JOB_OBJECT_MSG_ACTIVE_PROCESS_ZERO). Without a job or its port, the first process alone is waited for. */
    HANDLE job = CreateJobObjectW(NULL, NULL), port = NULL;
    if (job) {
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION limit; memset(&limit, 0, sizeof limit);
        limit.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        SetInformationJobObject(job, JobObjectExtendedLimitInformation, &limit, sizeof limit);
        port = CreateIoCompletionPort(INVALID_HANDLE_VALUE, NULL, 0, 1);
        JOBOBJECT_ASSOCIATE_COMPLETION_PORT link = {job, port};
        if (port && !SetInformationJobObject(job, JobObjectAssociateCompletionPortInformation, &link, sizeof link)) {
            CloseHandle(port); port = NULL;
        }
    }
    if (!CreateProcessW(exe, line, NULL, NULL, TRUE, CREATE_SUSPENDED, NULL, NULL, &si, &pi)) {
        if (port) CloseHandle(port);
        if (job) CloseHandle(job);
        return 0;
    }
    const bool in_job = job && AssignProcessToJobObject(job, pi.hProcess);
    ResumeThread(pi.hThread);
    CloseHandle(pi.hThread);
    /* The window coming to the front after a switch: the game that ended handed this program the right to set the foreground
     * (AllowSetForegroundWindow, rrhk_bundle.inc); it is handed on to the new game, which raises its window once. Windows refuses it
     * (error 87) until the new process has made its first call to the window system, long before it shows a window: asked again until then. */
    DWORD refused = 0;
    for (const ULONGLONG until = GetTickCount64() + FOREGROUND_MS;;) {
        refused = AllowSetForegroundWindow(pi.dwProcessId) ? 0 : GetLastError();
        if (refused != ERROR_INVALID_PARAMETER || GetTickCount64() >= until || WaitForSingleObject(pi.hProcess, 5) != WAIT_TIMEOUT) break;
    }
    if (refused)      /* no right came this far: the window may come up behind */
        fprintf(stderr, "[bundle] the foreground was not handed to the game (error %lu)\n", (unsigned long)refused);
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    if (in_job && port) {
        JOBOBJECT_BASIC_ACCOUNTING_INFORMATION count;
        DWORD message; ULONG_PTR key; LPOVERLAPPED detail;
        while (QueryInformationJobObject(job, JobObjectBasicAccountingInformation, &count, sizeof count, NULL) &&
               count.ActiveProcesses > 0 && GetQueuedCompletionStatus(port, &message, &key, &detail, INFINITE)) {
            if ((HANDLE)key == job && message == JOB_OBJECT_MSG_ACTIVE_PROCESS_ZERO) break;
        }
    }
    if (port) CloseHandle(port);
    if (job) CloseHandle(job);
    *exit_code = (int)code;
    return 1;
}
static void set_variable(const char *name, const PathChar *value) {
    wchar_t wide[64]; MultiByteToWideChar(CP_UTF8, 0, name, -1, wide, 64); SetEnvironmentVariableW(wide, value);
}
static void set_variable_utf8(const char *name, const char *value) {
    wchar_t wide[64], text[256];
    MultiByteToWideChar(CP_UTF8, 0, name, -1, wide, 64);
    if (!value) { SetEnvironmentVariableW(wide, NULL); return; }
    MultiByteToWideChar(CP_UTF8, 0, value, -1, text, 256); SetEnvironmentVariableW(wide, text);
}
#else
/* The game ends with this program, as the Windows job does (review S3): the child asks the kernel for SIGTERM when its parent
 * dies (Linux), and a SIGTERM, SIGINT or SIGHUP sent to the launcher is passed on to it. An execv that fails says so through a
 * close-on-exec pipe, so a game's own exit code 127 is never taken for « could not start ». */
static volatile sig_atomic_t game_pid;
static void forward_signal(int sig) { if (game_pid > 0) kill((pid_t)game_pid, sig); }
static int run_game(const PathChar *exe, char **args, int count, int *exit_code) {
    char **argv = (char **)calloc((size_t)count + 2, sizeof *argv);
    int report[2];
    if (!argv) return 0;
    if (pipe(report)) { free(argv); return 0; }
    fcntl(report[0], F_SETFD, FD_CLOEXEC); fcntl(report[1], F_SETFD, FD_CLOEXEC);
    argv[0] = (char *)exe;
    for (int i = 0; i < count; ++i) argv[i + 1] = args[i];
    const pid_t parent = getpid();
    pid_t child = fork();
    if (child < 0) { free(argv); close(report[0]); close(report[1]); return 0; }
    if (child == 0) {
        close(report[0]);
#ifdef __linux__
        prctl(PR_SET_PDEATHSIG, SIGTERM);
        if (getppid() != parent) _exit(127);              /* the launcher ended before the request: so does the game */
#else
        (void)parent;
#endif
        execv(exe, argv);
        const int error = errno;
        if (write(report[1], &error, sizeof error) < 0) _exit(127);
        _exit(127);
    }
    free(argv);
    close(report[1]);
    game_pid = (sig_atomic_t)child;
    struct sigaction pass_on;
    memset(&pass_on, 0, sizeof pass_on);
    pass_on.sa_handler = forward_signal;
    sigemptyset(&pass_on.sa_mask);
    sigaction(SIGTERM, &pass_on, NULL); sigaction(SIGINT, &pass_on, NULL); sigaction(SIGHUP, &pass_on, NULL);
    int error = 0;
    ssize_t said;
    while ((said = read(report[0], &error, sizeof error)) < 0 && errno == EINTR) {}
    close(report[0]);
    int status = 0;
    while (waitpid(child, &status, 0) < 0) if (errno != EINTR) { game_pid = 0; return 0; }
    game_pid = 0;
    if (said == (ssize_t)sizeof error) return 0;          /* execv failed */
    *exit_code = WIFEXITED(status) ? WEXITSTATUS(status) : 128 + (WIFSIGNALED(status) ? WTERMSIG(status) : 0);
    return 1;
}
static void set_variable(const char *name, const PathChar *value) { setenv(name, value, 1); }
static void set_variable_utf8(const char *name, const char *value) { if (value) setenv(name, value, 1); else unsetenv(name); }
#endif

/* Writes the stored game to its place in the bundle's folder unless an identical copy is there; 1 when ready. */
static int place_game(FILE *bundle, const Game *game, const PathChar *target) {
    if (file_matches(target, game)) {
#ifndef _WIN32
        /* an identical copy that lost its execute bit (a folder restored from a zip, a FAT volume) gets it back */
        struct stat st;
        if (!stat(target, &st) && (st.st_mode & 0111) != 0111) chmod(target, 0755);
#endif
        return 1;
    }
    PathChar staged[PATH_CAP], suffix[40];
#ifdef _WIN32
    _snwprintf(suffix, 40, L".part.%lu", (unsigned long)GetCurrentProcessId());
#else
    snprintf(suffix, sizeof suffix, ".part.%lu", (unsigned long)getpid());
#endif
    if (!path_suffix(staged, PATH_CAP, target, suffix)) return 0;
    FILE *out = open_file(staged, "wb");
    if (!out) return file_matches(target, game) ? 1 : 0;
    char hex[65];
    int ok = hash_range(bundle, game->offset, game->bytes, out, hex);
    ok = fclose(out) == 0 && ok;
    if (ok && strcmp(hex, game->sha256)) { remove_file(staged); return -1; }      /* the bundle itself is damaged */
#ifndef _WIN32
    if (ok) ok = chmod(staged, 0755) == 0;
#endif
    if (!ok || !replace_file(staged, target)) {
        remove_file(staged);
        return file_matches(target, game) ? 1 : 0;        /* someone else put the same bytes there meanwhile: ready all the same */
    }
    return 1;
}

/* Writes a game's cover beside the menu file (covers/<id>.bmp) for the host kit's screen of covers, unless the same picture is
 * there; a cover that cannot be written only costs its picture (the kit draws a label). 1 ready, 0 not written, -1 damaged. */
static int place_cover(FILE *bundle, const Game *game, const PathChar *covers) {
    static PathChar target[PATH_CAP], staged[PATH_CAP];       /* static: one call at a time (review M9) */
    PathChar name[80], suffix[40];
    char file[80], hex[65];
    snprintf(file, sizeof file, "%s.bmp", game->id);
    if (!to_path(file, name, 80) || !path_join(target, PATH_CAP, covers, name)) return 0;
    FILE *in = open_file(target, "rb");
    if (in) {
        const int same = hash_range(in, 0, game->cover_bytes, NULL, hex) && !strcmp(hex, game->cover_sha) && fgetc(in) == EOF;
        fclose(in);
        if (same) return 1;
    }
#ifdef _WIN32
    _snwprintf(suffix, 40, L".part.%lu", (unsigned long)GetCurrentProcessId());
#else
    snprintf(suffix, sizeof suffix, ".part.%lu", (unsigned long)getpid());
#endif
    if (!path_suffix(staged, PATH_CAP, target, suffix)) return 0;
    FILE *out = open_file(staged, "wb");
    if (!out) return 0;
    int ok = hash_range(bundle, game->cover_offset, game->cover_bytes, out, hex);
    ok = fclose(out) == 0 && ok;
    if (ok && strcmp(hex, game->cover_sha)) { remove_file(staged); return -1; }
    if (!ok || !replace_file(staged, target)) { remove_file(staged); return 0; }
    return 1;
}

/* One launcher per bundle folder at a time (review S7): a second start while the first runs (an impatient double-click) would
 * share its staging names, its menu file and its choice file. The lock is the system's, released however the first one ends.
 * 1 taken, 0 held by another launcher, -1 it cannot be made (the start goes on without it). */
static int take_lock(const PathChar *folder) {
    PathChar path[PATH_CAP];
    if (!path_join(path, PATH_CAP, folder, P("launcher.lock"))) return -1;
#ifdef _WIN32
    HANDLE lock = CreateFileW(path, GENERIC_READ | GENERIC_WRITE, 0, NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (lock != INVALID_HANDLE_VALUE) return 1;           /* kept open until this process ends; never inherited */
    return GetLastError() == ERROR_SHARING_VIOLATION ? 0 : -1;
#else
    const int fd = open(path, O_RDWR | O_CREAT | O_CLOEXEC, 0644);
    if (fd < 0) return -1;
    struct flock whole;
    memset(&whole, 0, sizeof whole);
    whole.l_type = F_WRLCK; whole.l_whence = SEEK_SET;
    if (!fcntl(fd, F_SETLK, &whole)) return 1;            /* kept until this process ends */
    const int busy = errno == EACCES || errno == EAGAIN;
    close(fd);
    return busy ? 0 : -1;
#endif
}

static int read_small(const PathChar *path, char *out, size_t cap) {
    FILE *f = open_file(path, "rb");
    if (!f) return 0;
    size_t n = fread(out, 1, cap - 1, f);
    fclose(f);
    out[n] = 0;
    while (n && (out[n - 1] == '\n' || out[n - 1] == '\r' || out[n - 1] == ' ')) out[--n] = 0;
    return n > 0;
}
static int find_game(const Manifest *m, const char *id) {
    for (int i = 0; id && i < m->count; ++i) if (!strcmp(m->games[i].id, id)) return i;
    return -1;
}

#ifdef _WIN32
int WINAPI WinMain(HINSTANCE instance, HINSTANCE previous, LPSTR command, int show) {
    (void)instance; (void)previous; (void)command; (void)show;
    int argc = 0;
    wchar_t **argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv) return EXIT_OPTION;
    IsGUIThread(TRUE);      /* a program of the window system from now on: the game that ends for a switch can hand it the foreground */
#define ARG_IS(i, text) (!wcscmp(argv[i], L##text))
#else
int main(int argc, char **argv) {
#define ARG_IS(i, text) (!strcmp(argv[i], text))
#endif
    /* static: eight paths of 32,768 characters would take half of a usual stack (review M9) */
    static PathChar self[PATH_CAP], home[PATH_CAP], folder[PATH_CAP], menu[PATH_CAP], choice[PATH_CAP], last[PATH_CAP], target[PATH_CAP],
                    part[PATH_CAP];
    char wanted[128] = "";
    int check = 0, passed = 0;
    PathChar **pass = (PathChar **)calloc((size_t)argc + 1, sizeof *pass);
    if (!pass) return EXIT_OPTION;
    for (int i = 1; i < argc; ++i) {
        if (ARG_IS(i, "--bundle-game")) {
            if (i + 1 >= argc) return EXIT_OPTION;
#ifdef _WIN32
            if (!WideCharToMultiByte(CP_UTF8, 0, argv[++i], -1, wanted, sizeof wanted, NULL, NULL)) return EXIT_OPTION;
#else
            snprintf(wanted, sizeof wanted, "%s", argv[++i]);
#endif
            continue;
        }
        if (ARG_IS(i, "--bundle-check")) { check = 1; quiet = 1; continue; }
        if (ARG_IS(i, "--headless")) quiet = 1;
        pass[passed++] = argv[i];
    }
    if (!self_path(self, PATH_CAP)) return fail(EXIT_NOT_BUNDLE, SAY_DAMAGED, "(own path)");
    memcpy(home, self, sizeof self);
    PathChar *slash = last_separator(home);
    if (!slash) return fail(EXIT_NOT_BUNDLE, SAY_DAMAGED, "(own path)");
    /* A bundle at a drive's or the filesystem's root keeps the root's separator ("E:\", "/"): the game takes no "E:" (review S1). */
#ifdef _WIN32
    if (slash == home + 2 && home[1] == L':') slash[1] = 0; else *slash = 0;
#else
    if (slash == home) slash[1] = 0; else *slash = 0;
#endif
    choose_language(home);

    /* The footer and the manifest. The file is never inherited by the game (review minor 6). */
#ifdef _WIN32
    FILE *bundle = open_file(self, "rbN");
#else
    FILE *bundle = open_file(self, "rbe");
#endif
    if (!bundle) return fail(EXIT_NOT_BUNDLE, SAY_DAMAGED, "(cannot read itself)");
    unsigned char foot[FOOTER_BYTES];
#ifdef _WIN32
    const uint64_t length = !_fseeki64(bundle, 0, SEEK_END) ? (uint64_t)_ftelli64(bundle) : 0;
#else
    const uint64_t length = !fseeko(bundle, 0, SEEK_END) ? (uint64_t)ftello(bundle) : 0;
#endif
    if (length < FOOTER_BYTES || !read_at(bundle, length - FOOTER_BYTES, foot, FOOTER_BYTES) || memcmp(foot + 56, BUNDLE_MAGIC, 8) ||
            u32le(foot + 52) != FOOTER_VERSION)
        return fail(EXIT_NOT_BUNDLE, SAY_DAMAGED, "(no footer)");
    const uint64_t manifest_offset = u64le(foot + 32), manifest_bytes = u64le(foot + 40);
    if (manifest_bytes == 0 || manifest_bytes > MAX_MANIFEST || manifest_offset + manifest_bytes + FOOTER_BYTES != length)
        return fail(EXIT_NOT_BUNDLE, SAY_DAMAGED, "(manifest place)");
    char *text = (char *)malloc((size_t)manifest_bytes + 1);
    if (!text || !read_at(bundle, manifest_offset, text, (size_t)manifest_bytes)) return fail(EXIT_NOT_BUNDLE, SAY_DAMAGED, "(manifest)");
    {
        Sha256 s; char hex[65], expected[65];
        sha_init(&s); sha_update(&s, text, (size_t)manifest_bytes); sha_hex(&s, hex);
        for (int i = 0; i < 32; ++i) snprintf(expected + 2 * i, 3, "%02x", foot[i]);
        if (strcmp(hex, expected)) return fail(EXIT_NOT_BUNDLE, SAY_DAMAGED, "(manifest digest)");
    }
    text[manifest_bytes] = 0;
    JParser parser = {text, text + manifest_bytes, NULL, 0, 0, 0};
    static Manifest m;
    if (!load_manifest(&parser, manifest_offset, u32le(foot + 48), &m)) return fail(EXIT_NOT_BUNDLE, SAY_DAMAGED, "(manifest content)");

    if (check) {
        char hex[65];
        if (!hash_range(bundle, 0, m.launcher_bytes, NULL, hex) || strcmp(hex, m.launcher_sha)) return fail(EXIT_DAMAGED, SAY_DAMAGED, "(launcher)");
        int bad = 0;
        for (int i = 0; i < m.count; ++i) {
            char cover[65];
            const int ok = hash_range(bundle, m.games[i].offset, m.games[i].bytes, NULL, hex) && !strcmp(hex, m.games[i].sha256) &&
                (!m.games[i].cover_sha || (hash_range(bundle, m.games[i].cover_offset, m.games[i].cover_bytes, NULL, cover) &&
                                           !strcmp(cover, m.games[i].cover_sha)));
            printf("%s\t%s\t%s\n", ok ? "ok" : "damaged", m.games[i].id, m.games[i].title);
            bad |= !ok;
        }
        fflush(stdout);
        return bad ? EXIT_DAMAGED : 0;
    }

    /* datas/bundles/<folder>: the stored games, the menu file, the last game played. */
    static PathChar name[PATH_CAP];
    if (!path_join(folder, PATH_CAP, home, P("datas")) || !make_folder(folder) || !path_join(part, PATH_CAP, folder, P("bundles")) ||
            !make_folder(part) || !to_path(m.folder, name, PATH_CAP) || !path_join(folder, PATH_CAP, part, name) || !make_folder(folder))
        return fail(EXIT_START, SAY_WRITE, "(folder)");
    if (!take_lock(folder)) {             /* the bundle is open already: that start shows its game, this one goes away quietly */
        fprintf(stderr, "[bundle] this bundle is already open\n");
        return EXIT_ALREADY;
    }
    if (!path_join(menu, PATH_CAP, folder, P("menu.txt")) || !path_join(choice, PATH_CAP, folder, P("menu.txt.choice")) ||
            !path_join(last, PATH_CAP, folder, P("last.txt")))
        return fail(EXIT_START, SAY_WRITE, "(paths)");
    {
        size_t cap = 64 + strlen(m.name);
        for (int i = 0; i < m.count; ++i) cap += strlen(m.games[i].title) + 68;
        char *lines = (char *)malloc(cap);
        if (!lines) return fail(EXIT_START, SAY_WRITE, "(memory)");
        size_t used = (size_t)snprintf(lines, cap, "%s\n%s\n", MENU_HEADER, m.name);
        for (int i = 0; i < m.count; ++i) used += (size_t)snprintf(lines + used, cap - used, "%s\t%s\n", m.games[i].id, m.games[i].title);
        if (!write_text(menu, lines)) return fail(EXIT_START, SAY_WRITE, "(menu)");
        free(lines);
    }
    /* The covers of the screen of covers, beside the menu file (covers/<id>.bmp). None is a reason to stop: a cover that cannot be
     * written, or that is damaged in the bundle (--bundle-check says so), is left out and the kit draws the game's label. */
    {
        static PathChar covers[PATH_CAP];
        if (path_join(covers, PATH_CAP, folder, P("covers")) && make_folder(covers))
            for (int i = 0; i < m.count; ++i)
                if (m.games[i].cover_sha && place_cover(bundle, &m.games[i], covers) < 0)
                    fprintf(stderr, "[bundle] the cover of %s is damaged: left out\n", m.games[i].title);
    }
    char remembered[128] = "";
    int index = find_game(&m, wanted[0] ? wanted : NULL);
    if (wanted[0] && index < 0) return fail(EXIT_OPTION, SAY_START, "(no such game)");
    if (index < 0 && read_small(last, remembered, sizeof remembered)) index = find_game(&m, remembered);
    if (index < 0) index = 0;

    int exit_code = 0;
    for (int round = 0;; ++round) {
        const Game *game = &m.games[index];
        if (!to_path(game->executable, name, PATH_CAP) || !path_join(target, PATH_CAP, folder, name)) return fail(EXIT_START, SAY_WRITE, "(game path)");
        const int placed = place_game(bundle, game, target);
        if (placed < 0) return fail(EXIT_DAMAGED, SAY_DAMAGED, game->title);
        if (!placed) return fail(EXIT_START, SAY_WRITE, game->title);
        char line[80];
        snprintf(line, sizeof line, "%s\n", game->id);
        write_text(last, line);                                       /* the bundle opens on it next time (Arthur, 6 Dec 2026) */
        remove_file(choice);
        set_variable("RETRO_RECOMP_HOME", home);
        set_variable("RETRO_RECOMP_BUNDLE", menu);
        set_variable_utf8("RETRO_RECOMP_BUNDLE_GAME", game->id);
        /* The screen of covers opens by itself on the first game of a start the player made (a double-click: no game asked);
         * after a switch the new game's window comes to the front (rrhk_bundle.inc). */
        set_variable_utf8("RETRO_RECOMP_BUNDLE_START", round == 0 && !wanted[0] ? "1" : NULL);
        set_variable_utf8("RETRO_RECOMP_BUNDLE_RAISE", round > 0 ? "1" : NULL);
        {
            char pid[24];
#ifdef _WIN32
            snprintf(pid, sizeof pid, "%lu", (unsigned long)GetCurrentProcessId());
#else
            snprintf(pid, sizeof pid, "%lu", (unsigned long)getpid());
#endif
            set_variable_utf8("RETRO_RECOMP_BUNDLE_LAUNCHER", pid);
        }
        if (round == 1) {
            /* Custom settings were asked for the first game only (D36): the next one follows its own switch. */
            set_variable_utf8("RETRO_RECOMP_SETTINGS", NULL);
            set_variable_utf8("RETRO_RECOMP_SETTINGS_SHARED", NULL);
        }
        if (!run_game(target, pass, passed, &exit_code)) return fail(EXIT_START, SAY_START, game->title);
        char chosen[128];
        const int next = read_small(choice, chosen, sizeof chosen) ? find_game(&m, chosen) : -1;
        remove_file(choice);
        if (next < 0) break;
        index = next;
    }
    fclose(bundle);
    return exit_code;
}
