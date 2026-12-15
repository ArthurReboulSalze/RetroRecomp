/* This game's own settings, switched in the game (D36, amended 3 December 2026: Arthur's yes to an F2 row and to a game started
 * outside Retro-Recomp following it). Included by rrhk_input.c after the D36 resolver, whose statics it shares.
 *
 * One truth: the key `enabled` (1 or 0) of the profile's header section [Retro-Recomp.Profile]. The game reads and writes it, the
 * converter's front-end and Compiled Games read and write the same key (retrorecomp/game_profiles.py), so both show the game's
 * choice. Without RETRO_RECOMP_SETTINGS the game looks for its own profile, datas/profiles/<executable name without .exe>.ini,
 * and uses it when `enabled=1`. The variable, when set, still names the profile (D36 unchanged). Switched on, a profile that does
 * not exist yet is made from the machine's settings as the converter makes it (the base file without the base-only keys, under a
 * header); one that exists is used as it was. Switched off, `enabled=0` is written and the profile is kept for the way back.
 * A multiplayer session never reads nor switches a profile. */

#ifndef _WIN32
#include <unistd.h>                    /* readlink */
#endif

static wchar_t own_profile[32768];     /* datas/profiles/<exe name>.ini, or "" when the name is refused */
static wchar_t profile_current[32768]; /* the profile this run uses or last used (the variable's or the game's own) */
/* The switch made under a variable (the front-end's start) wins over it for the rest of the process, a restart from the menu
 * included: -1 none, 0 off, 1 on, with the variable's value it was made under. Without a variable the header alone decides. */
static int profile_choice = -1;
static wchar_t choice_variable[1024];

#define RRHK_PROFILE_HEADER L"Retro-Recomp.Profile"

static bool profile_enabled(const wchar_t *path) { return rr_ini_int(RRHK_PROFILE_HEADER, L"enabled", 0, path) == 1; }

/* The executable's own file name: its whole path's last part. */
static bool executable_name(wchar_t *out, size_t cap) {
    out[0] = 0;
#ifdef _WIN32
    static wchar_t path[32768];
    const DWORD n = GetModuleFileNameW(NULL, path, 32768);
    if (!n || n >= 32768) return false;
    const wchar_t *slash = wcsrchr(path, L'\\');
#else
    static char utf8[4096];
    static wchar_t path[4096];
    const ssize_t n = readlink("/proc/self/exe", utf8, sizeof utf8 - 1);
    if (n <= 0 || (size_t)n >= sizeof utf8 - 1) return false;
    utf8[n] = 0;
    if (!rr_from_utf8(utf8, path, 4096)) return false;
    const wchar_t *slash = wcsrchr(path, L'/');
#endif
    return !rr_wide_copy(out, cap, slash ? slash + 1 : path);
}

/* The game's own profile name, as retrorecomp/game_profiles.profile_file_name gives it: the executable's name without a final
 * ".exe" (any case), then ".ini". A name the name test refuses has none here (the converter gives such a game a hashed name, which
 * reaches it through the variable): the row is then not offered. */
static void own_profile_path(void) {
    own_profile[0] = 0;
    static wchar_t name[1024];
    if (!rrhk.data_dir[0] || !executable_name(name, 1000)) return;
    size_t n = wcslen(name);
    if (n >= 4 && name[n - 4] == L'.' && towlower(name[n - 3]) == L'e' && towlower(name[n - 2]) == L'x' && towlower(name[n - 1]) == L'e')
        name[n -= 4] = 0;
    if (rr_wide_append(name, 1024, L".ini") || !rrhk_profile_name_ok(name)) return;
    if (rr_wide_copy(own_profile, 32768, rrhk.data_dir) || rr_wide_append(own_profile, 32768, RR_SLASH_W L"profiles" RR_SLASH_W) ||
        rr_wide_append(own_profile, 32768, name))
        own_profile[0] = 0;
}

/* D68: this game's key in the [<Console>.Frame] section of the base file: « g » and the 64-bit FNV-1a of the executable's name (without a
 * final ".exe", in UTF-8), in hexadecimal. A short ASCII key: an INI file Windows writes in the ANSI code page would make two Japanese
 * names the same « ???? », and a long name passes an entry's 256 bytes on Linux (review of 15 December 2026). D36's profile is a file
 * of its own, named by the system in Unicode: its names never go inside an INI. false: no name (refused, as for a profile). */
bool rrhk_game_key(wchar_t *out, size_t cap) {
    static wchar_t name[1024];
    static char utf8[4096];
    if (cap < 18 || !executable_name(name, 1000)) return false;
    size_t n = wcslen(name);
    if (n >= 4 && name[n - 4] == L'.' && towlower(name[n - 3]) == L'e' && towlower(name[n - 2]) == L'x' && towlower(name[n - 1]) == L'e')
        name[n -= 4] = 0;
    if (!n || rr_wide_append(name, 1024, L".ini") || !rrhk_profile_name_ok(name)) return false;
    name[n] = 0;
    if (!rr_to_utf8(name, utf8, sizeof utf8)) return false;
    unsigned long long hash = 1469598103934665603ull;
    for (const unsigned char *c = (const unsigned char *)utf8; *c; ++c) { hash ^= *c; hash *= 1099511628211ull; }
    swprintf(out, cap, L"g%016llx", hash);
    return true;
}

/* ---- The first copy: retrorecomp/game_profiles.profile_text, unit for unit (tests/test_game_profiles.py compares them) ---- */

static unsigned unit_lower(unsigned c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }
/* Python's \s and strip() for the characters these files hold (ASCII names, values in any script): the ASCII spaces only. */
static bool unit_space(unsigned c) { return c == ' ' || (c >= 9 && c <= 13) || (c >= 0x1c && c <= 0x1f); }

/* `text` (n units) lower-cased and without the spaces around it, into `out` (ASCII only matters: the base-only names are ASCII). */
static size_t trimmed_lower(const unsigned *text, size_t n, char *out, size_t cap) {
    size_t a = 0, b = n, k = 0;
    while (a < b && unit_space(text[a])) ++a;
    while (b > a && unit_space(text[b - 1])) --b;
    for (size_t i = a; i < b && k + 1 < cap; ++i) out[k++] = (char)(text[i] < 128 ? unit_lower(text[i]) : '?');
    out[k] = 0;
    return k;
}

/* game_profiles.is_base_only, on names already trimmed and lower-cased. */
static bool base_only_key(const char *section, const char *key) {
    if (!strcmp(section, "interface")) return !strcmp(key, "language");
    if (!strcmp(section, "fallbackrecording") || !strcmp(section, "mice") || !strcmp(section, "lightgun") || !strncmp(section, "wheel.", 6))
        return true;
    if (!strcmp(section, "neogeo.runtime")) return !strcmp(key, "aes");
    if (!strcmp(section, "manettes")) return !strcmp(key, "pad_light");     /* D61: this PC's pads */
    const char *dot = strchr(section, '.');
    if (dot && dot > section && !strcmp(dot, ".frame")) return true;      /* D68: each game's framing, keyed by the game */
    if (dot && dot > section && !strcmp(dot, ".options")) return !strcmp(key, "audio_device");
    /* [^.]+\.gamepad\.player\d+ */
    if (dot && dot > section && !strncmp(dot, ".gamepad.player", 15)) {
        const char *digits = dot + 15;
        if (!*digits) return false;
        for (const char *d = digits; *d; ++d) if (*d < '0' || *d > '9') return false;
        return !strcmp(key, "device") || !strcmp(key, "name");
    }
    return false;
}

/* One line (units [a, b), its end included): a section's name, or an entry's key, or neither. */
static bool line_section(const unsigned *u, size_t a, size_t b, char *name, size_t cap) {
    while (a < b && unit_space(u[a])) ++a;
    if (a >= b || u[a] != '[') return false;
    size_t c = a + 1;
    while (c < b && u[c] != ']') ++c;
    if (c >= b) return false;
    trimmed_lower(u + a + 1, c - a - 1, name, cap);
    return true;
}
static bool line_key(const unsigned *u, size_t a, size_t b, char *key, size_t cap) {
    while (a < b && unit_space(u[a])) ++a;
    if (a >= b || u[a] == '=' || u[a] == ';' || u[a] == '#' || unit_space(u[a])) return false;
    size_t e = a;
    while (e < b && u[e] != '=') ++e;
    if (e >= b) return false;
    trimmed_lower(u + a, e - a, key, cap);
    return true;
}
/* The end of the line that starts at `a`: after its \n, \r\n or lone \r (Python's splitlines for these files). */
static size_t line_end(const unsigned *u, size_t a, size_t n) {
    while (a < n && u[a] != '\n' && u[a] != '\r') ++a;
    if (a < n && u[a] == '\r' && a + 1 < n && u[a + 1] == '\n') return a + 2;
    return a < n ? a + 1 : n;
}

/* The bytes of a new profile, from the base file's `data` (NULL: none): its header, then the base file without the base-only
 * keys; a section left with nothing but what was taken out goes with it. UTF-16 (a byte-order mark) stays UTF-16 (little end, as
 * Python writes it), UTF-8 with a mark keeps its mark, anything else goes through byte for byte. *size: the length; NULL: no memory. */
static unsigned char *profile_bytes(const unsigned char *data, size_t length, size_t *size) {
    int encoding = 0;                     /* 0 bytes, 1 UTF-8 with its mark, 2 UTF-16 LE, 3 UTF-16 BE */
    size_t start = 0;
    if (length >= 2 && data[0] == 0xff && data[1] == 0xfe) encoding = 2, start = 2;
    else if (length >= 2 && data[0] == 0xfe && data[1] == 0xff) encoding = 3, start = 2;
    else if (length >= 3 && data[0] == 0xef && data[1] == 0xbb && data[2] == 0xbf) encoding = 1, start = 3;
    const size_t width = encoding >= 2 ? 2 : 1, n = (length - start) / width;
    unsigned *u = (unsigned *)malloc((n + 1) * sizeof *u);
    char *keep = (char *)malloc(n + 1);
    if (!u || !keep) { free(u); free(keep); return NULL; }
    for (size_t i = 0; i < n; ++i) {
        const unsigned char *p = data + start + i * width;
        u[i] = encoding == 2 ? (unsigned)(p[0] | p[1] << 8) : encoding == 3 ? (unsigned)(p[0] << 8 | p[1]) : p[0];
    }
    bool crlf = false;
    for (size_t i = 0; i + 1 < n; ++i) if (u[i] == '\r' && u[i + 1] == '\n') { crlf = true; break; }
#ifdef _WIN32
    if (!n) crlf = true;
#endif
    memset(keep, 1, n);
    /* sections: drop the base-only entries; a section whose every entry went goes whole */
    char section[128], key[128];
    size_t at = 0;
    while (at < n) {
        size_t end = line_end(u, at, n);
        if (!line_section(u, at, end, section, sizeof section)) { at = end; continue; }
        const size_t head = at;
        bool dropped = false, kept_keys = false;
        at = end;
        while (at < n) {
            end = line_end(u, at, n);
            char other[128];
            if (line_section(u, at, end, other, sizeof other)) break;
            if (line_key(u, at, end, key, sizeof key)) {
                if (base_only_key(section, key)) { dropped = true; memset(keep + at, 0, end - at); }
                else kept_keys = true;
            }
            at = end;
        }
        if (dropped && !kept_keys) memset(keep + head, 0, at - head);
    }
    static const char *const header[] = {"[Retro-Recomp.Profile]", "schema=1", "enabled=1", "created_by=game", ""};
    size_t units = 0;
    for (int h = 0; h < 5; ++h) units += strlen(header[h]) + (crlf ? 2 : 1);
    for (size_t i = 0; i < n; ++i) units += keep[i] != 0;
    const size_t out_width = encoding >= 2 ? 2 : 1, mark = encoding >= 2 ? 2 : encoding == 1 ? 3 : 0;
    unsigned char *out = (unsigned char *)malloc(mark + units * out_width + 1);
    if (!out) { free(u); free(keep); return NULL; }
    size_t k = 0;
    if (encoding >= 2) { out[k++] = 0xff; out[k++] = 0xfe; }
    else if (encoding == 1) { out[k++] = 0xef; out[k++] = 0xbb; out[k++] = 0xbf; }
#define PUT(c) do { const unsigned put_c = (c); out[k++] = (unsigned char)(put_c & 0xff); if (out_width == 2) out[k++] = (unsigned char)(put_c >> 8); } while (0)
    for (int h = 0; h < 5; ++h) {
        for (const char *c = header[h]; *c; ++c) PUT((unsigned char)*c);
        if (crlf) PUT('\r');
        PUT('\n');
    }
    for (size_t i = 0; i < n; ++i) if (keep[i]) PUT(u[i]);
#undef PUT
    free(u); free(keep);
    *size = k;
    return out;
}

/* Make `target` from the base file as it is read now: beside its place, then moved over it, so nothing reads half a file. */
static bool profile_create(const wchar_t *target) {
    unsigned char *data = NULL;
    size_t length = 0;
    FILE *in = base_read[0] ? rr_fopen(base_read, L"rb") : NULL;
    if (in) {
        size_t cap = 0;
        for (;;) {
            if (length == cap) {
                unsigned char *grown = (unsigned char *)realloc(data, cap = cap ? cap * 2 : 65536);
                if (!grown) { free(data); fclose(in); return false; }
                data = grown;
            }
            const size_t got = fread(data + length, 1, cap - length, in);
            if (!got) break;
            length += got;
        }
        fclose(in);
    }
    size_t size = 0;
    unsigned char *bytes = profile_bytes(data ? data : (const unsigned char *)"", length, &size);
    free(data);
    if (!bytes) return false;
    static wchar_t folder[32768], temporary[32768];
    bool ok = !rr_wide_copy(folder, 32768, rrhk.data_dir) && !rr_wide_append(folder, 32768, RR_SLASH_W L"profiles") &&
              !rr_wide_copy(temporary, 32768, target) && !rr_wide_append(temporary, 32768, L".tmp") &&
              (rr_mkdir(rrhk.data_dir) || rr_exists(rrhk.data_dir)) && (rr_mkdir(folder) || rr_exists(folder));
    FILE *out = ok ? rr_fopen(temporary, L"wb") : NULL;
    if (out) {
        ok = fwrite(bytes, 1, size, out) == size && rr_flush_file(out);
        ok = fclose(out) == 0 && ok;
        ok = ok && rr_replace(temporary, target);
        if (!ok) rr_remove(temporary);
    } else ok = false;
    free(bytes);
    return ok;
}

/* ---- The row (rrhk_options.c) and its action (rrhk_events.c) ---- */

static bool profile_session(void) { const char *s = getenv(RRHK_SESSION_ENV); return s && s[0]; }

/* The profile the variable names, when it exists (on or off): the one the switch turns. */
static bool variable_profile(wchar_t *out, size_t cap) {
    wchar_t name[1024];
    return profile_variable(name, 1024) && rrhk_profile_resolve(rrhk.data_dir, name, false, out, cap) == RRHK_PROFILE_ACTIVE;
}

/* The row is offered: not in a session, and the game has a profile to switch (the variable's, or its own name). */
bool rrhk_profile_switch_offered(void) {
    static wchar_t named[32768];
    return !profile_session() && (own_profile[0] || variable_profile(named, 32768));
}
bool rrhk_profile_switch_on(void) { return profile_state == RRHK_PROFILE_ACTIVE; }

/* A launch that asked for the console's settings (`play --no-profile`). */
static bool profile_shared_asked(void) { const char *s = getenv(RRHK_PROFILE_SHARED_ENV); return s && s[0]; }
/* What the launch said: the variable's name, "|shared" for the console's settings, "" nothing (the header alone decides). */
static void launch_context(wchar_t *out, size_t cap) {
    if (!profile_variable(out, cap)) out[0] = 0;
    if (!out[0] && profile_shared_asked()) rr_wide_copy(out, cap, L"|shared");
}
/* The choice of this run, kept with what the launch said (see profile_choice). */
static void profile_choose(int choice) {
    wchar_t context[1024];
    launch_context(context, 1024);
    profile_choice = choice;
    rr_wide_copy(choice_variable, 1024, context);
}
/* The choice applies: one was made, under what the launch says now. Without either variable the header decides. */
static bool profile_chosen(void) {
    if (profile_choice < 0) return false;
    wchar_t context[1024];
    launch_context(context, 1024);
    return context[0] && !wcscmp(context, choice_variable);
}

/* The switch: the files only; the caller reads every setting again (rrhk_load_bindings recomputes the paths). false: nothing
 * changed, the profile could not be made or written (« Config unavailable »). */
bool rrhk_profile_switch(bool on) {
    if (profile_session()) return false;
    if (on) {
        static wchar_t target[32768];
        if (!variable_profile(target, 32768) && rr_wide_copy(target, 32768, own_profile)) return false;
        if (!target[0]) return false;
        if (!profile_file(target) && !profile_create(target)) return false;
        if (!profile_enabled(target) && !rr_ini_set(RRHK_PROFILE_HEADER, L"enabled", L"1", target)) return false;
        if (rr_wide_copy(profile_current, 32768, target)) return false;
        profile_choose(1);
        return true;
    }
    if (profile_state == RRHK_PROFILE_ACTIVE && profile_file(rrhk.ini_file) &&
        !rr_ini_set(RRHK_PROFILE_HEADER, L"enabled", L"0", rrhk.ini_file))
        return false;
    profile_choose(0);
    return true;
}
