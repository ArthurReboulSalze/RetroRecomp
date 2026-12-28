// Retro-Recomp Amiga session (see amiga_session.h). Original Retro-Recomp code, MIT; links vAmiga Core (MPL-2.0), adapted at
// build time by retrorecomp/amiga_vamiga.py.
//
// The machine boots an authored 512 KiB boot ROM (Kickstart-shaped header, then code that turns the overlay off, quiets
// interrupts and DMA, and waits): nothing of a Kickstart. After one frame the host lays out the WHDLoad memory as WHDLoad
// does (BaseMem from 0 in chip RAM, ExpMem then the slave in slow RAM), relocates the slave over itself, sets the CPU state
// WHDLoad 20.1 gives ws_GameLoader (read in the private oracle: SR $2000, marked registers, A0 = resload base, A7 = top of
// BaseMem) and enters it. Each entry of the resload table carries a CPU breakpoint: when the CPU reaches one, the call is
// answered by native/amiga_whdload/rr_resload.c and the CPU returns to the caller, with no emulated cycle for the call.
//
// A floppy game (RrAmigaGame.disks) takes none of that: the player's Kickstart is the machine's ROM, its start disk is in df0 and the machine
// starts as a real one does at power-on (open_floppy). An Amiga 500 with 512 KiB of chip RAM and the 512 KiB expansion.
#include "vaconfig.h"
#include "Emulator.h"
#include "Amiga.h"

extern "C" {
#include "rr_resload.h"
}
#include "amiga_disksave.h"
#include "amiga_disk_wait.h"
#include "amiga_savefile.h"
#include "amiga_session.h"
#include "../wide_digest.h"
#include "../disk_loading.h"

#include <algorithm>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <set>
#include <string>
#include <string_view>
#include <vector>

namespace fs = std::filesystem;
using namespace vamiga;

namespace vamiga::moira { extern bool (*rr_moira_native)(Moira &, u32 pc, u16 opcode); extern u32 rr_moira_trap_base, rr_moira_trap_size; }

// The ROM overlay is over for good (amiga_vamiga.py, Memory.cpp): set once our boot ROM has cleared it, before the slave starts.
namespace vamiga { extern bool rr_overlay_over; }

static constexpr uint32_t SLOW_BASE = 0xC00000;
static constexpr uint32_t SLOW_SIZE = 0x180000;     // 1.5 MiB of slow RAM: ExpMem, then the slave area
// ExpMem in fast RAM: a Zorro II board configured at $200000 (up to 8 MiB, as an A500 with a RAM expansion has it); the slave area then
// takes the start of the slow RAM. On the Amiga 500, only an ExpMem too large for the slow RAM goes there; one that fits keeps the slow
// layout. On the Amiga 1200, every ExpMem goes there since 1.15.7 (Arthur, 20 December 2026: « Pour tous »): the slow RAM sits on the chip
// bus, and games whose code runs from ExpMem were slower than on an A1200 with a fast RAM card, as WHDLoad is usually run (Alien Breed
// Tower Assault reached its first level about 1,200 frames later, Banshee about 1,800). That layout moved the addresses of code in ExpMem
// and in the slave area of those installs: the conversion drops what it remembers or receives there (amiga_conversion.moved_window).
static constexpr uint32_t FAST_BASE = 0x200000;
static constexpr uint32_t FAST_MAX = 0x800000;
static uint32_t slow_slave_area(uint32_t exp_size) { return (SLOW_BASE + exp_size + 0xFFF) & ~0xFFFu; }
static bool exp_in_fast(uint32_t exp_size, int model) {
    return exp_size && (model == RR_AMIGA_MODEL_A1200 || slow_slave_area(exp_size) + 0x7FFF0 >= SLOW_BASE + SLOW_SIZE);
}
static constexpr const char STATE_MAGIC[16] = "RRAMIGA-STATE-8";
static constexpr int FIRST_LINE_PAL = 32, FIRST_LINE_NTSC = 26, FIRST_TEXEL = 308;
// Denise's horizontal counter, in super-hires pixels, at texel 0 of a line (HBLANK_MIN * 8, Denise::updateBorderBuffer): the
// display window's edges (DIWSTRT/DIWSTOP, in that unit) land on picture column (edge - SHRES_AT_TEXEL0 - FIRST_TEXEL) / 2.
static constexpr int SHRES_AT_TEXEL0 = HBLANK_MIN * 8;

// One disk of a floppy game: the player's image, its tracks as the drive holds them, and those the game changed (since it left the drive).
struct GameDisk {
    const uint8_t *image = nullptr;
    uint32_t size = 0;
    std::vector<std::vector<uint8_t>> original;
    uint64_t digest = 0;                                    // of the image: what its save file belongs to
    rr_amiga_disksave::Tracks changed;
    rr_amiga_disksave::Slot slot;                           // its save file
};

static std::string lower(std::string s);
// The volume name of an AmigaDOS disk in lower case, from its root block (block 880 of a double-density disk), or empty.
static std::string volume_name(const uint8_t *image, uint32_t size) {
    if (size < 881 * 512) return "";
    const uint8_t *root = image + 880 * 512;
    static const uint8_t type[4] = {0, 0, 0, 2}, kind[4] = {0, 0, 0, 1};
    if (memcmp(root, type, 4) || memcmp(root + 508, kind, 4) || !root[432] || root[432] > 30) return "";
    return lower(std::string((const char *)root + 433, root[432]));
}

struct RrAmigaSession {
    Emulator *emu = nullptr;
    Amiga *amiga = nullptr;
    std::map<std::string, std::vector<uint8_t>> files;   // lower-case name -> bytes
    fs::path save_dir;
    rr_amiga_savefile::Known known;                       // what the save folder holds, as this run knows it
    std::set<std::string> held_files;                     // an install's saved files that another program holds since the start (save_read.h)
    bool folder_gone = false;                            // the drive or the share of the install's saves did not answer at the start: every name is held
    unsigned held_refused = 0;                            // the times the player is to be told of them
    bool saves = false, ntsc = false;
    int model = RR_AMIGA_MODEL_A500;
    RrResloadHost host{};
    RrResload rl{};
    uint32_t resload_table = 0;
    uint64_t frame = 0;
    long calls = 0;
    std::string error, log;
    bool quit = false;         // the install ended itself with resload_Abort(TDREASON_OK): a normal exit, not a failure
    unsigned joy = 0;
    int mouse_left = 0, mouse_right = 0;
    unsigned joy2 = 0;              // the joystick of port 1 (the second player's), held bits
    int port1_mode = 0;             // RR_AMIGA_PORT1_FOLLOW, _MOUSE or _JOYSTICK (the player's choice; not part of a state)
    int cpu_factor = 1;             // rr_amiga_cpu_factor: 1, 2 or 4 (the player's choice; a state load keeps it)
    // The device port 1 holds (1: the joystick). vAmiga keeps its own private: this copy moves with the calls that move it (a mouse
    // motion or button plugs the mouse, a joystick action the joystick, a forced mode or a state load sets it).
    int port1_joystick = 0;
    uint8_t keys[128] = {};
    bool no_keyboard = false;                            // the slave's WHDLF_NoKbd, or a floppy: nothing here touches its keyboard interrupt
    std::vector<int16_t> pcm;
    std::vector<uint32_t> picture;
    int lines = 0;
    // An interlaced screen (LACE) is drawn as a long and a short field in turn. The picture weaves the field of this frame with the one
    // of the frame before into twice the lines (`rows`); one field alone is shown line-doubled. Where the screen moves, the field of
    // the frame before is replaced by this field's own lines (weave()). The held field and the one before it are part of a quick state.
    int rows = 0;
    std::vector<uint32_t> held;      // the field of the last frame, while LACE is set (lines rows)
    int held_lof = -1;               // its long-frame bit, -1: none held
    uint64_t held_frame = 0;         // the frame it ended
    std::vector<uint32_t> prior;     // the field of the frame before that one (the parity of the next frame's field)
    int prior_lof = -1;
    uint64_t prior_frame = 0;
    bool view_seen = false;
    int view[4] = {};          // union of the display windows opened so far: left, top, right, bottom (picture columns, rows)
    bool observing = false, native = false;
    std::set<std::pair<uint32_t, std::string>> observed;
    struct Observed { uint32_t pc; int length; uint8_t bytes[16]; };
    std::vector<Observed> last_observed;                     // `observe`: what each address showed last
    uint64_t interpreted_count = 0;
    // The Blitter's counters by shape (BLTCON0 and BLTCON1 without the shift fields): blits, and words or line steps, in a specialised routine (native) and in vAmiga's microprogram (interpreted).
    struct BlitCount { void (*run)(void *) = nullptr; uint64_t native_blits = 0, native_words = 0, interpreted_blits = 0, interpreted_words = 0; };
    std::map<uint32_t, BlitCount> blit;
    // The player's own record, and the window it was told last.
    void (*recorder)(uint32_t, const uint8_t *, unsigned) = nullptr;
    uint32_t window = 0, window_last = 0;
    uint8_t window_bytes[16] = {};
    bool window_set = false;
    std::map<std::string, std::string> display;               // lower-case name -> the name as the install spells it
    std::vector<std::pair<std::string, uint32_t>> listing;    // the files as resload_Examine/ExNext/ListFiles see them
    std::vector<uint8_t> kick;                                // the player's Kickstart (host memory only)
    uint32_t kick_base = 0, kick_size = 0;                    // where it sits in ExpMem once loaded (0: not loaded)
    uint64_t kick_interpreted = 0;
    // The Kickstart's instructions run on the interpreter while observing: the address and the words as they stand (a slave patches
    // some). Written beside the observations, in the conversion's private work folder only; the library keeps the addresses alone.
    std::set<std::pair<uint32_t, std::string>> kick_observed;
    // A multiplayer session (RrAmigaGame.session): every seat starts from the install's own files, and what the game saves stays in
    // memory (`overlay`, entries appended, the last one of a name wins), part of the in-process snapshot, never written to disk. The
    // recorder notes nothing while side effects are off (a silent frame, a guest).
    bool session = false, effects = true;
    std::vector<uint8_t> overlay;    // OVERLAY_CAP bytes, sized once at the start; `overlay_used` of them hold entries
    size_t overlay_used = 0;
    // A floppy game: its disks, the one in df0 (or going in: `disk_wait`, the frames before it does), and since when that disk holds
    // something its save file does not.
    bool floppy = false;
    std::vector<GameDisk> disks;
    size_t disk_at = 0;
    int disk_wait = 0;
    unsigned disks_late = 0;                     // rr_amiga_saves_late
    uint64_t disk_dirty = 0;
    // The change of disk without the player (disk_auto): the watch of df0, the requests the conversion saw, the next trial, whether a
    // trial runs (its frames are taken back), and the frame a fire press answers the game's request.
    rr_amiga_diskwait::Watch watch;
    std::vector<rr_amiga_diskwait::Cue> disk_cues;
    bool cue_pictures = false;
    RrDiskLoading loading = {};              // of the host alone: in no quick state, read by nothing of the machine
    std::vector<std::string> volumes;        // the disks' AmigaDOS names, '' for one that has none of its own
    bool auto_disk = false, trial = false;
    void (*alive)(void) = nullptr;   // called now and then while a trial runs: the window answers the system
    size_t try_next = 0;
    unsigned auto_refused[2] = {};   // trials that changed nothing: after a poll, after a request the conversion saw
    uint64_t press_at = 0;
    struct AutoChange { uint64_t frame; unsigned disk; bool press; };
    std::vector<AutoChange> auto_changes;
    std::vector<uint8_t> idle;       // the state of the machine's parts no game of ours uses (idle_parts): kept at the start, the same in any image
};

static RrAmigaSession *S;   // the hooks of Moira and of the resload layer reach the one session of the process

// The saves of a session (RrAmigaSession.overlay): each entry is the name's length (2 bytes, little-endian), the name (lower case), 1
// when the file was removed, the size (4 bytes) and the bytes. 2 MiB hold a WHDLoad install's high-score files and a saved disk image
// (880 KiB) twice; a save that still does not fit once the older entries of each name are dropped is told the disk is full, the same
// on every seat.
static constexpr size_t OVERLAY_CAP = 2u << 20;

static uint32_t le32(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }

// The entry at `at`, when it is whole inside the `used` bytes: the length of its name and the size of its bytes. false: it is not.
static bool overlay_entry(const uint8_t *p, size_t used, size_t at, size_t &length, uint32_t &size) {
    if (at > used || used - at < 7) return false;
    length = (size_t)p[at] | (size_t)p[at + 1] << 8;
    if (used - at - 7 < length) return false;
    size = le32(p + at + 3 + length);
    return used - at - 7 - length >= size;
}

// Each entry in order: its name, removed, size, bytes. It stops at an entry that is not whole.
template <class F> static void overlay_walk(const uint8_t *p, size_t used, F &&f) {
    size_t length = 0;
    uint32_t size = 0;
    for (size_t at = 0; overlay_entry(p, used, at, length, size); at += 7 + length + size)
        f(std::string((const char *)p + at + 2, length), p[at + 2 + length] != 0, p + at + 7 + length, size);
}

// Saves that come from outside (the host's, or those of a state image): whole entries only, to the last byte, each a name the save
// folder could hold, and no more than the session's memory holds. Checked before a byte is kept; no allocation (a rollback loads too).
static bool overlay_valid(const uint8_t *p, size_t used, size_t capacity) {
    if (used > capacity) return false;
    size_t at = 0, length = 0;
    uint32_t size = 0;
    while (at < used) {
        if (!overlay_entry(p, used, at, length, size) || p[at + 2 + length] > 1) return false;
        if (!rr_amiga_savefile::inside_folder(std::string_view((const char *)p + at + 2, length))) return false;
        at += 7 + length + size;
    }
    return true;
}

// The last entry of `key`: -1 none, 0 removed, 1 there (its bytes in `data`, `size`).
static int overlay_find(const std::string &key, const uint8_t **data, uint32_t *size) {
    int found = -1;
    overlay_walk(S->overlay.data(), S->overlay_used, [&](const std::string &name, bool removed, const uint8_t *bytes, uint32_t n) {
        if (name != key) return;
        found = removed ? 0 : 1; *data = bytes; *size = n;
    });
    return found;
}

// Appends an entry; when it does not fit, the older entries of each name go first. false: the disk is full.
static bool overlay_put(const std::string &key, const uint8_t *data, uint32_t size, bool removed) {
    const size_t need = 7 + key.size() + size;
    if (key.size() > 0xFFFF) return false;
    if (S->overlay_used + need > S->overlay.size()) {
        std::map<std::string, std::vector<uint8_t>> last;
        overlay_walk(S->overlay.data(), S->overlay_used, [&](const std::string &name, bool gone, const uint8_t *bytes, uint32_t n) {
            std::vector<uint8_t> entry;
            entry.push_back((uint8_t)name.size()); entry.push_back((uint8_t)(name.size() >> 8));
            entry.insert(entry.end(), name.begin(), name.end());
            entry.push_back(gone ? 1 : 0);
            for (int b = 0; b < 4; b++) entry.push_back((uint8_t)(n >> (8 * b)));
            entry.insert(entry.end(), bytes, bytes + n);
            last[name] = std::move(entry);
        });
        last.erase(key);
        size_t at = 0;
        for (auto &e : last) { memcpy(S->overlay.data() + at, e.second.data(), e.second.size()); at += e.second.size(); }
        S->overlay_used = at;
        if (at + need > S->overlay.size()) return false;
    }
    uint8_t *p = S->overlay.data() + S->overlay_used;
    p[0] = (uint8_t)key.size(); p[1] = (uint8_t)(key.size() >> 8);
    memcpy(p + 2, key.data(), key.size());
    p[2 + key.size()] = removed ? 1 : 0;
    for (int b = 0; b < 4; b++) p[3 + key.size() + b] = (uint8_t)(size >> (8 * b));
    if (size) memcpy(p + 7 + key.size(), data, size);
    S->overlay_used += need;
    return true;
}

// UTF-8 text to a path (std::filesystem::u8path is deprecated in C++20).
static fs::path upath(const std::string &s) { return fs::path(std::u8string(s.begin(), s.end())); }
static std::string utf8(const fs::path &p) { auto u = p.generic_u8string(); return std::string(u.begin(), u.end()); }

static std::string lower(std::string s) { std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return (char)std::tolower(c); }); return s; }

// The guest names its files in ISO-8859-1 (the Amiga's character set); the install's names are kept here in UTF-8, as
// the converter wrote them. A name crossing the resload layer is converted each way (Déjà Vu asks for "déjà vu").
static std::string from_latin1(const char *guest) {
    std::string out;
    for (const unsigned char *c = (const unsigned char *)guest; *c; c++) {
        if (*c < 0x80) out += (char)*c;
        else { out += (char)(0xC0 | (*c >> 6)); out += (char)(0x80 | (*c & 0x3F)); }
    }
    return out;
}
static std::string to_latin1(const std::string &text) {
    std::string out;
    for (size_t i = 0; i < text.size(); i++) {
        unsigned char c = (unsigned char)text[i];
        if (c < 0x80) { out += (char)c; continue; }
        if ((c & 0xE0) == 0xC0 && i + 1 < text.size()) {
            unsigned code = (unsigned)(c & 0x1F) << 6 | ((unsigned char)text[i + 1] & 0x3F);
            out += code < 0x100 ? (char)code : '?';
            i++;
            continue;
        }
        out += '?';                                          // beyond ISO-8859-1: no Amiga name can ask for it
        while (i + 1 < text.size() && ((unsigned char)text[i + 1] & 0xC0) == 0x80) i++;
    }
    return out;
}
static std::string key_of(const char *guest) { return lower(from_latin1(guest)); }
static uint8_t peek(void *, uint32_t a) { return S->amiga->mem.spypeek8<Accessor::CPU>(a); }
static void poke(void *, uint32_t a, uint8_t v) { S->amiga->mem.patch(a, (u8)v); }
static uint16_t peek16(uint32_t a) { return (uint16_t)(peek(nullptr, a) << 8 | peek(nullptr, a + 1)); }
static uint32_t peek32(uint32_t a) { return (uint32_t)peek16(a) << 16 | peek16(a + 2); }
static void poke32(uint32_t a, uint32_t v) { for (int k = 0; k < 4; k++) poke(nullptr, a + k, (uint8_t)(v >> (24 - 8 * k))); }
static bool in_ram(uint32_t pc) { return pc < 0xA00000 || (pc >= 0xC00000 && pc < 0xDC0000); }
// The host bytes behind a span of the slow RAM or of the fast RAM board, or nullptr.
static uint8_t *host_ram(uint32_t a, uint32_t size) {
    Memory &mem = S->amiga->mem;
    if (mem.slow && a >= SLOW_BASE && a + size <= SLOW_BASE + (uint32_t)mem.slowRamSize()) return mem.slow + (a - SLOW_BASE);
    if (mem.fast && a >= FAST_BASE && a + size <= FAST_BASE + (uint32_t)mem.fastRamSize()) return mem.fast + (a - FAST_BASE);
    return nullptr;
}

// One display window (vAmiga's ViewportMsg: super-hires columns, lines) into the union, in picture coordinates. A window that
// does not close on its line or frame (stop at or before start) is open to the picture's edge; an unset start or a sliver is
// not a window.
static void note_viewport(RrAmigaSession *s, const ViewportMsg &v) {
    const int origin = SHRES_AT_TEXEL0 + FIRST_TEXEL, first = s->ntsc ? FIRST_LINE_NTSC : FIRST_LINE_PAL;
    // DIWSTRT not written yet (the reset state the boot leaves, 0): no window. Denise's smallest start is $002 ($008 scaled).
    if (v.hstrt < 8 || v.vstrt <= 0) return;
    int x0 = (v.hstrt - origin) / 2, x1 = v.hstop > v.hstrt ? (v.hstop - origin + 1) / 2 : RR_AMIGA_PICTURE_WIDTH;
    int y0 = v.vstrt - first, y1 = v.vstop > v.vstrt ? v.vstop - first : s->lines;
    x0 = std::clamp(x0, 0, RR_AMIGA_PICTURE_WIDTH); x1 = std::clamp(x1, 0, RR_AMIGA_PICTURE_WIDTH);
    y0 = std::clamp(y0, 0, s->lines); y1 = std::clamp(y1, 0, s->lines);
    if (x1 - x0 < 64 || y1 - y0 < 32) return;
    if (!s->view_seen) { s->view[0] = x0; s->view[1] = y0; s->view[2] = x1; s->view[3] = y1; s->view_seen = true; return; }
    s->view[0] = std::min(s->view[0], x0); s->view[1] = std::min(s->view[1], y0);
    s->view[2] = std::max(s->view[2], x1); s->view[3] = std::max(s->view[3], y1);
}

static int file_cb(void *, const char *name, const uint8_t **data, uint32_t *size) {
    const std::string key = key_of(name);
    if (S->session) {
        const int saved = overlay_find(key, data, size);
        if (saved >= 0) return saved;
    }
    auto it = S->files.find(key);
    if (it == S->files.end()) return 0;
    *data = it->second.data();
    *size = (uint32_t)it->second.size();
    return 1;
}

// The install's files for resload_Examine/ExNext/ListFiles: taken again at index 0 (saves may have added some), spelled as
// the install spells them.
static int list_cb(void *, uint32_t index, const char **name, uint32_t *size) {
    if (index == 0) {
        S->listing.clear();
        // A session's saves: the last entry of each name, over the install's files (in name order, as the map gives them).
        std::map<std::string, std::pair<bool, uint32_t>> saved;
        if (S->session)
            overlay_walk(S->overlay.data(), S->overlay_used, [&](const std::string &key, bool removed, const uint8_t *, uint32_t n) {
                saved[key] = {removed, n};
            });
        std::map<std::string, uint32_t> all;
        for (auto &f : S->files) all[f.first] = (uint32_t)f.second.size();
        for (auto &f : saved) {
            if (f.second.first) all.erase(f.first);
            else all[f.first] = f.second.second;
        }
        for (auto &f : all) {
            auto shown = S->display.find(f.first);
            S->listing.push_back({to_latin1(shown != S->display.end() ? shown->second : f.first), f.second});
        }
    }
    if (index >= S->listing.size()) return 0;
    *name = S->listing[index].first.c_str();
    *size = S->listing[index].second;
    return 1;
}

#ifdef RR_AMIGA_NATIVE
// The native code of this game (retrorecomp/amiga_codegen.py): the instruction known at this pc for the opcode the CPU has latched. It goes on
// by itself to the instructions it knows come next; a step can never sit on a trap of the resload table, which stops the CPU before it runs.
typedef void (*RrAmigaCode)(void *);
extern "C" RrAmigaCode rr_amiga_lookup(uint32_t pc, uint16_t opcode);
extern "C" uint64_t rr_amiga_native_total, rr_amiga_translated_total, rr_amiga_swept_total, rr_amiga_learned_total, rr_amiga_walked_total, rr_amiga_kick_total;
extern "C" const uint32_t *rr_amiga_run_flags;
extern "C" uint32_t rr_amiga_kick_base, rr_amiga_kick_size;
// The specialised routines of this game's Blitter shapes (retrorecomp/amiga_codegen.py).
typedef struct { uint16_t con0, con1; RrAmigaCode run; } RrAmigaBlitShape;
extern "C" const RrAmigaBlitShape rr_amiga_blit_shapes[];
extern "C" const unsigned rr_amiga_blit_shape_count;
#endif
// A blit begins: count it under its shape, and give the slot event this shape's routine if the game has one. A line blit never has one.
static void (*blit_begin(u16 con0, u16 con1, u32 size))(void *) {
    auto &count = S->blit[(uint32_t)(con0 & 0x0fff) << 16 | (con1 & 0x001f)];
    if (count.run && S->native) { count.native_blits++; count.native_words += size; return count.run; }
    count.interpreted_blits++;
    count.interpreted_words += size;
    return nullptr;
}
// Where the native code counts the Kickstart's copy in ExpMem, and where the CPU finds the window and the copy: a JSR of the Kickstart to
// code outside it leaves the copy's address, as WHDLoad's relocated Kickstart would, and the copy runs at the ROM address (amiga_vamiga.py).
// Only a 256 KiB Kickstart (1.x) is redirected: the slaves that load the 512 KiB Kickstart 3.1 themselves (resload_LoadKick) gave a green
// screen with it (Spot, Jouster 3, Super Loopz on the Amiga 1200), so a 512 KiB image keeps its ROM return addresses.
static void native_kick_window() {
    if (S->floppy) return;                                 // the Kickstart is the ROM itself: there is no copy
#ifdef RR_AMIGA_NATIVE
    rr_amiga_kick_base = S->kick_base;
    rr_amiga_kick_size = S->kick_size;
#endif
    const u32 redirected = S->kick_size == 0x40000 ? S->kick_size : 0;
    vamiga::moira::rr_moira_kick_size = redirected;
    vamiga::moira::rr_moira_kick_low = redirected ? 0x1000000u - redirected : 0;
    vamiga::moira::rr_moira_kick_copy = S->kick_base;
}

// The player's Kickstart into ExpMem, when the slave's request matches it. The image keeps the addresses it was built for (no
// relocation table): vAmiga's WOM (the A1000's writable ROM, left unlocked) is pointed at the copy, so the window
// $FC0000-$FFFFFF reads and writes the same bytes as ExpMem, and what the slave patches or writes into the image through either
// address is what runs. A 256 KiB image (Kickstart 1.x) takes $FC0000-$FFFFFF and stays writable there; a 512 KiB one (3.x)
// takes the whole $F80000 window, read-only there as an A1200's ROM is (the slave patches it through ExpMem).
// The window over the copy in ExpMem (on), or vAmiga's own ROM mapping (off, around a snapshot).
static void kick_window(bool on) {
    if (!S->kick_size || S->floppy) return;
    Memory &mem = S->amiga->mem;
    uint8_t *copy = on ? host_ram(S->kick_base, S->kick_size) : nullptr;
    mem.wom = copy;
    mem.womMask = copy ? S->kick_size - 1 : 0;
    mem.womIsLocked = copy && S->kick_size == 0x80000;     // locked: banks $F8-$FF all show the copy (unlocked, $F8-$FB show the boot ROM)
    mem.updateMemSrcTables();
}

static int kick_cb(void *, uint32_t size, uint16_t crc16, const char *, uint32_t destination) {
    if (S->kick.size() != size || !(size == 0x40000 || size == 0x80000)) return 0;
    if (!host_ram(destination, size) || (destination & (size - 1)) != 0) return 0;
    for (uint32_t i = 0; i < size; i++) poke(nullptr, destination + i, S->kick[i]);
    if (rr_resload_crc16(&S->rl, destination, size) != crc16) {
        for (uint32_t i = 0; i < size; i++) poke(nullptr, destination + i, 0);
        return 0;
    }
    S->kick_base = destination;
    S->kick_size = size;
    native_kick_window();
    kick_window(true);
    return 1;
}

static uint32_t kick_low() { return 0x1000000u - S->kick_size; }
static bool in_kickstart(uint32_t pc) {
    // The window the writable-ROM alias covers ($FC0000-$FFFFFF for a 256 KiB image, $F80000- for 512 KiB), or the copy in ExpMem; the
    // authored boot ROM below the window is not the Kickstart.
    return S->kick_size && (pc >= kick_low() || (pc >= S->kick_base && pc < S->kick_base + S->kick_size));
}

// A save goes to the game's own folder (and replaces the install's file there on the next start). Below that folder only (a name
// that would leave it is refused), through a temporary file that replaces the old one once every byte reached the disk
// (amiga_savefile.h); the game's view of the file changes only when the disk took the save, so a refused write is reported to the
// slave (disk full) and leaves both the file and what the game reads back as they were.
static int save_cb(void *, const char *name, uint32_t offset, const uint8_t *data, uint32_t size, int whole) {
    const std::string key = key_of(name);
    if ((S->saves || S->session) && !rr_amiga_savefile::inside_folder(key)) return RR_DOS_WRITE_PROTECTED;
    std::vector<uint8_t> next;
    if (whole) next.assign(data, data + size);
    else {
        const uint8_t *was = nullptr;
        uint32_t was_size = 0;
        if (file_cb(nullptr, name, &was, &was_size)) next.assign(was, was + was_size);
        if (next.size() < (size_t)offset + size) next.resize((size_t)offset + size, 0);
        std::copy(data, data + size, next.begin() + offset);
    }
    if (S->session) return overlay_put(key, next.data(), (uint32_t)next.size(), false) ? 0 : RR_DOS_DISK_FULL;
    if (S->saves && (S->folder_gone || S->held_files.count(key))) S->held_refused++;
    else if (S->saves) {
        if (!rr_amiga_savefile::replace_file(S->save_dir / upath(key), next)) return RR_DOS_DISK_FULL;
        S->known.put(key, next);
    }
    S->files[key] = std::move(next);
    return 0;
}

static int remove_cb(void *, const char *name) {
    const std::string key = key_of(name);
    // A name the folder could not hold names no file: there is nothing to note, and every entry of the overlay stays one `overlay_valid` takes.
    if (S->session) { if (rr_amiga_savefile::inside_folder(key)) overlay_put(key, nullptr, 0, true); return 0; }
    S->files.erase(key);
    if (S->saves && (S->folder_gone || S->held_files.count(key))) S->held_refused++;
    else if (S->saves && rr_amiga_savefile::inside_folder(key)) { std::error_code ec; fs::remove(S->save_dir / upath(key), ec); if (!ec) S->known.drop(key); }
    return 0;
}

// The player's own record (kind 22 of native/runtime_feedback.c): 16 bytes at an interpreted instruction, which the conversion walks into instructions, so that the bounded record holds
// more of them. An instruction that follows the one before in the window it was told just now needs no record of its own, as long as the window still holds its opcode.
static void record_window(uint32_t pc) {
    if (S->window_set && pc > S->window_last && pc - S->window_last <= 10 && pc - S->window + 1 < 16 &&
        peek(nullptr, pc) == S->window_bytes[pc - S->window] && peek(nullptr, pc + 1) == S->window_bytes[pc - S->window + 1]) {
        S->window_last = pc;
        return;
    }
    for (uint32_t i = 0; i < 16; i++) S->window_bytes[i] = peek(nullptr, pc + i);
    S->recorder(pc, S->window_bytes, 16);
    S->window = S->window_last = pc;
    S->window_set = true;
}

// The `length` bytes (16 at most) at `pc` join the observations. A loop shows the same ones millions of times: those last seen at an
// address are kept aside, and only others go through the set.
static void observe(std::set<std::pair<uint32_t, std::string>> &seen, uint32_t pc, int length) {
    uint8_t bytes[16] = {};
    for (int i = 0; i < length; i++) bytes[i] = peek(nullptr, pc + (uint32_t)i);
    if (S->last_observed.empty()) S->last_observed.resize(1u << 16);
    auto &last = S->last_observed[(pc >> 1) & 0xFFFF];
    if (last.length == length && last.pc == pc && !memcmp(last.bytes, bytes, sizeof bytes)) return;
    last.pc = pc; last.length = length;
    memcpy(last.bytes, bytes, sizeof bytes);
    char hex[33];
    for (int i = 0; i < length; i++) snprintf(hex + 2 * i, 3, "%02x", bytes[i]);
    seen.insert({pc, hex});
}

// Observation and native steps: the hook Moira calls before each instruction (true: a native step ran it).
static bool instruction_hook(vamiga::moira::Moira &m, u32 pc, u16 op) {
#ifdef RR_AMIGA_NATIVE
    if (S->native) {
        if (RrAmigaCode run = rr_amiga_lookup(pc, op)) { run(&m); return true; }
    }
#else
    (void)m; (void)op;
#endif
    S->interpreted_count++;
    // The Kickstart's own code (the window, or its copy in ExpMem) is counted apart. Its bytes are the player's: what is observed
    // here stays in the conversion's private work folder, where the image itself is, and only the addresses are remembered.
    // Judged on the address the bus sees: the 68000 and the 68EC020 drive 24 address lines, so a pc whose top byte is set (a program
    // that jumped through a wrong pointer and runs through memory) is not the Kickstart's unless its low 24 bits are. Before, every such
    // pc counted as Kickstart and its address made the conversion stop on « Unsupported Kickstart address » (players' reports of 1.12.1:
    // Berlin 1948, Racter and five more), hiding the game's own crash.
    const uint32_t bus = pc & 0xFFFFFFu;
    if (in_kickstart(bus)) {
        S->kick_interpreted++;
        if (S->observing && bus >= kick_low()) {
            observe(S->kick_observed, bus, (int)std::min<uint32_t>(S->model == RR_AMIGA_MODEL_A1200 ? 16 : 12, 0x1000000u - bus) & ~1);
        }
        return false;
    }
    if (S->recorder && S->effects && in_ram(pc)) record_window(pc);
    if (S->observing && in_ram(pc)) {
        // 12 bytes hold any 68000 instruction (10 at most). On the A1200, 16 (the bound of every machine's observations) hold every
        // 68EC020 instruction but a MOVE between two full-extension modes (up to 22 bytes), which stays interpreted and counted.
        observe(S->observed, pc, S->model == RR_AMIGA_MODEL_A1200 ? 16 : 12);
    }
    return false;
}
static void update_hook() { vamiga::moira::rr_moira_native = (S->native || S->observing) ? instruction_hook : nullptr; }

static uint32_t boot_end;          // the address of the boot ROM's last instruction, where it waits
static std::vector<uint8_t> boot_rom() {
    std::vector<uint8_t> rom(512 * 1024, 0);
    const uint16_t head[] = {0x1114, 0x4EF9, 0x00F8, 0x00D2};
    const uint16_t code[] = {
        0x46FC, 0x2700,                          // move.w #$2700,sr
        0x13FC, 0x0003, 0x00BF, 0xE201,          // move.b #3,$bfe201   (CIA-A DDRA: OVL, LED out)
        0x13FC, 0x0002, 0x00BF, 0xE001,          // move.b #2,$bfe001   (OVL off: chip RAM at 0)
        0x33FC, 0x7FFF, 0x00DF, 0xF09A,          // move.w #$7fff,$dff09a (INTENA)
        0x33FC, 0x7FFF, 0x00DF, 0xF096,          // move.w #$7fff,$dff096 (DMACON)
        0x33FC, 0x7FFF, 0x00DF, 0xF09C,          // move.w #$7fff,$dff09c (INTREQ)
        // CIA-B as the system leaves it when a slave starts (read on the real WHDLoad: DDRA $C0, DDRB $FF, no drive selected): the
        // disk lines are outputs, so a read of PRB gives back what the game wrote (a slave reads the side-select bit of $bfd100 to
        // know which side of a disk the game asked for). The values are written before the directions so nothing is selected.
        0x13FC, 0x00F8, 0x00BF, 0xD000,          // move.b #$f8,$bfd000 (CIA-B PRA)
        0x13FC, 0x00FF, 0x00BF, 0xD100,          // move.b #$ff,$bfd100 (CIA-B PRB: no drive selected, motor off)
        0x13FC, 0x00C0, 0x00BF, 0xD200,          // move.b #$c0,$bfd200 (CIA-B DDRA)
        0x13FC, 0x00FF, 0x00BF, 0xD300,          // move.b #$ff,$bfd300 (CIA-B DDRB)
        // The two event counters (CIA-A's counts the frames, CIA-B's the lines) start at 0 and run, as WHDLoad's autodoc says (the
        // "event" row of its table): a reset stops a counter until its low byte is written. Sierra Soccer waits for CIA-A's and
        // starts neither (13 December 2026).
        0x13FC, 0x0000, 0x00BF, 0xEA01,          // move.b #$0,$bfea01 (CIA-A, bits 16 to 23: the counter stops)
        0x13FC, 0x0000, 0x00BF, 0xE901,          // move.b #$0,$bfe901 (bits 8 to 15)
        0x13FC, 0x0000, 0x00BF, 0xE801,          // move.b #$0,$bfe801 (bits 0 to 7: the counter runs)
        0x13FC, 0x0000, 0x00BF, 0xDA00,          // move.b #$0,$bfda00 (CIA-B, the same)
        0x13FC, 0x0000, 0x00BF, 0xD900,          // move.b #$0,$bfd900 (bits 8 to 15)
        0x13FC, 0x0000, 0x00BF, 0xD800,          // move.b #$0,$bfd800 (bits 0 to 7)
        // The Blitter's word masks, open as a Kickstart leaves them after its own copies (WHDLoad's autodoc gives no value, but says
        // the system changes them). Hammer Boy copies its screens with the Blitter and never sets them: with 0 it copies nothing.
        0x33FC, 0xFFFF, 0x00DF, 0xF044,          // move.w #$ffff,$dff044 (BLTAFWM)
        0x33FC, 0xFFFF, 0x00DF, 0xF046,          // move.w #$ffff,$dff046 (BLTALWM)
        // The priority of the sprites over the playfields as graphics.library leaves it ($0024, BPLCON2: every sprite in front, its
        // view's own value, which the Kickstart writes at boot). A register cannot be read back, so the value stays for the slave, and a
        // game that never writes it draws its sprites in front: Alpha-1's ship flew behind the stars and the clouds with the reset's 0.
        0x33FC, 0x0024, 0x00DF, 0xF104,          // move.w #$0024,$dff104 (BPLCON2)
        0x60FE};                                 // bra.s *
    auto put = [&](size_t at, const uint16_t *w, size_t n) {
        for (size_t i = 0; i < n; i++) { rom[at + 2 * i] = (uint8_t)(w[i] >> 8); rom[at + 2 * i + 1] = (uint8_t)w[i]; }
    };
    put(0, head, 4);
    put(0xD2, code, sizeof code / 2);
    boot_end = 0x00F80000u + 0xD2 + (uint32_t)sizeof code - 2;
    return rom;
}

// Where the slave's image is: its own instructions reach data at an odd address on the 68000 too, as on a 68020 (amiga_vamiga.py).
static void slave_window(uint32_t base, uint32_t size) {
    vamiga::moira::rr_moira_slave_base = base;
    vamiga::moira::rr_moira_slave_size = size;
}

static void jump(CPU &cpu, uint32_t pc) { cpu.setPC(pc); cpu.setIRD(peek16(pc)); cpu.setIRC(peek16(pc + 2)); }

// A jump into the resload table stops the machine's run loop (amiga_vamiga.py: one comparison after each instruction).
static void set_traps() {
    vamiga::moira::rr_moira_trap_base = S->resload_table;
    vamiga::moira::rr_moira_trap_size = S->floppy ? 0 : 4 * RR_RESLOAD_ENTRIES;     // a floppy game has no resload table
}

static FILE *open_file(const char *path, const char *mode) {
#ifdef _WIN32
    std::wstring wide_mode(mode, mode + strlen(mode));
    return _wfopen(upath(path).c_str(), wide_mode.c_str());
#else
    return fopen(path, mode);
#endif
}

static bool fail(char *error, size_t size, const std::string &why) { if (error && size) snprintf(error, size, "%s", why.c_str()); return false; }

// WHDLoad runs a Kickstart where it loads it, at the start of ExpMem, its addresses relocated. Here the image is in ExpMem too, but runs at
// its ROM address (native_kick_window), so the names its lists hold are there. The Kickstart code that recent slaves carry looks a name up
// only when it lies in ExpMem (a guard against wild pointers): from the ws_ExpMem address to a size above it. Every name would be refused and
// the system would stop in an alert (TV Sports Football, 13 December 2026). The size is taken up to the end of the 24-bit address space, the
// ROM included; the lower bound stays. The sequence: movea.l ws_ExpMem(pc),a1; cmpa.l a1,a0; bcs.b; adda.l #size,a1; cmpa.l a1,a0; bcc.b.
static int widen_name_check(uint32_t slave, uint32_t size, uint32_t exp_base) {
    int found = 0;
    for (uint32_t at = slave + 52; at + 18 <= slave + size; at += 2) {
        if (peek16(at) != 0x227A || at + 2 + (uint32_t)(int32_t)(int16_t)peek16(at + 2) != slave + 32) continue;
        if (peek16(at + 4) != 0xB1C9 || peek16(at + 6) >> 8 != 0x65 || peek16(at + 8) != 0xD3FC || peek16(at + 14) != 0xB1C9 || peek16(at + 16) >> 8 != 0x64) continue;
        poke32(at + 10, 0x01000000u - exp_base);
        found++;
    }
    return found;
}

static bool enter_slave(const RrAmigaGame *game, char *error, size_t error_size) {
    const uint8_t *slave = game->slave;
    size_t n = game->slave_size;
    auto be32 = [&](size_t o) -> uint32_t { return o + 4 <= n ? (uint32_t)slave[o] << 24 | (uint32_t)slave[o + 1] << 16 | (uint32_t)slave[o + 2] << 8 | slave[o + 3] : 0; };
    // The ws_ header of the first code hunk (the slave was checked by the converter: hunk file, WHDLOADS id).
    size_t p = 4;
    while (be32(p) && p < n) p += 4 + 4 * (size_t)be32(p);
    p += 4;
    uint32_t first = be32(p + 4), last = be32(p + 8);
    p += 12 + 4 * (size_t)(last - first + 1) + 8;
    if (p + 36 > n) return fail(error, error_size, "The slave's header is truncated.");
    uint16_t version = (uint16_t)(slave[p + 12] << 8 | slave[p + 13]);
    uint16_t flags = (uint16_t)(slave[p + 14] << 8 | slave[p + 15]);
    S->no_keyboard = (flags & 0x40) != 0;
    // From a 68010 up WHDLoad's own handler reads the keyboard's CIA before the program's (amiga_vamiga.py); a 68000 has no VBR to move.
    vamiga::moira::rr_moira_whdload_keyboard = S->model == RR_AMIGA_MODEL_A1200 && !S->no_keyboard;
    uint32_t base_mem = be32(p + 16);
    int32_t exp_mem = version >= 8 ? (int32_t)be32(p + 32) : 0;
    uint32_t exp_size = exp_mem < 0 ? (uint32_t)-exp_mem : (uint32_t)exp_mem;
    bool fast = exp_in_fast(exp_size, S->model);
    uint32_t exp_base = !exp_size ? 0 : fast ? FAST_BASE : SLOW_BASE;
    uint32_t slave_area = fast ? SLOW_BASE : slow_slave_area(exp_size);
    S->resload_table = slave_area + 0x40000;
    uint32_t stack_top = slave_area + 0x7FFF0;
    uint32_t chip = (uint32_t)S->amiga->mem.chipRamSize();
    if (stack_top >= SLOW_BASE + SLOW_SIZE || base_mem > chip || n > 0x3F000)
        return fail(error, error_size, "The install's memory does not fit the Amiga 500 layout (BaseMem, ExpMem or slave too large).");
    if (fast) {
        // The board waits in its autoconfig state since the power-on; it is given $200000 as the Kickstart's expansion code would.
        if (exp_size > FAST_MAX || (uint32_t)S->amiga->mem.fastRamSize() < exp_size)
            return fail(error, error_size, "The install's ExpMem is larger than the 8 MiB of fast RAM an Amiga 500 expansion gives.");
        S->amiga->zorro.pokeACF(0xE80048, (u8)(FAST_BASE >> 16));
        if (S->amiga->ramExpansion.getBaseAddr() != FAST_BASE) return fail(error, error_size, "The fast RAM board could not be configured.");
    }

    // BaseMem and ExpMem filled as WHDLoad does: BaseMem with $CCCCCCCC and ExpMem with $DDDDDDDD (its autodoc, WHDLF_ClearMem; both were
    // $CCCCCCCC until the next release), or 0 with WHDLF_ClearMem; $0 = 0, $4 = $F0000001.
    const bool clear = (flags & 0x1000) != 0;
    for (uint32_t a = 0; a < base_mem; a += 4) poke32(a, clear ? 0 : 0xCCCCCCCCu);
    for (uint32_t a = 0; a < exp_size; a += 4) poke32(exp_base + a, clear ? 0 : 0xDDDDDDDDu);
    poke32(0, 0);
    poke32(4, 0xF0000001u);
    for (size_t i = 0; i < n; i++) poke(nullptr, slave_area + (uint32_t)i, slave[i]);
    for (uint32_t k = 0; k < RR_RESLOAD_ENTRIES; k++) poke32(S->resload_table + 4 * k, 0x4E754E71);

    const bool writable = game->save_dir || S->session;     // a session's saves stay in memory (RrAmigaSession.overlay)
    S->host = RrResloadHost{nullptr, peek, poke, file_cb, writable ? save_cb : nullptr, writable ? remove_cb : nullptr, nullptr};
    S->host.list = list_cb;
    S->host.kickstart = kick_cb;
    if (S->model == RR_AMIGA_MODEL_A1200) {
        // The 68EC020's instruction cache: what resload_FlushCache (and every load or patch, as WHDLoad clears the caches after
        // them) empties, and what resload_SetCPU and resload_SetCACR switch. The A500's 68000 has none, so its host keeps neither.
        S->host.flush = [](void *) { CPU &cpu = S->amiga->cpu; cpu.setCACR(cpu.getCACR() | 0x8u); };
        S->host.cacr = [](void *, uint32_t value, uint32_t mask) -> uint32_t {
            CPU &cpu = S->amiga->cpu;
            // exec's CACR bits for the instruction cache are the 68020's own (EnableI 0, FreezeI 1, ClearI 3); the 68EC020 has no data cache.
            uint32_t old = cpu.getCACR() & 0x3u;
            uint32_t now = ((old & ~mask) | (value & mask)) & 0xBu;
            cpu.setCACR(now | 0x8u);       // both calls leave the cache empty (WHDLoad's autodoc)
            return old;
        };
    }
    rr_resload_init(&S->rl, &S->host, slave_area, version, flags);
    if (S->model == RR_AMIGA_MODEL_A1200) {
        S->rl.attn_flags = 0x0003u;    // AFF_68010 | AFF_68020, as exec reports a 68EC020 without an FPU
        S->rl.chip_rev = 0x000Fu;      // GFXF_HR_AGNUS | GFXF_HR_DENISE | GFXF_AA_ALICE | GFXF_AA_LISA
    }
    for (int k = 0; k < 5; k++) S->rl.custom[k] = game->custom[k];
    S->rl.exp_mem_size = exp_size;
    S->rl.scratch = S->resload_table + 0x1000;
    S->rl.time_days = 8035; S->rl.time_mins = 12 * 60; S->rl.time_ticks = 0;
    if (S->ntsc) { S->rl.eclock = 715909u; S->rl.monitor = 0x00011000u; }
    uint32_t regs[16] = {0};
    regs[8] = slave_area;                          // resload_Relocate of the slave over itself
    regs[15] = stack_top;
    RrResload boot = S->rl; boot.slave_version = 20;
    if (rr_resload_call(&boot, 0x50, regs) != RR_RESLOAD_RETURN) return fail(error, error_size, std::string("Slave relocation: ") + boot.message);
    uint32_t loader = slave_area + peek16(slave_area + 24);   // ws_GameLoader
    if (exp_base) poke32(slave_area + 32, exp_base);          // ws_ExpMem now holds the address, as WHDLoad does
    // ws_keydebug as WHDLoad leaves it. Its autodoc: « Starting WHDLoad version 17.0 the contents of this variable is ignored. It is always
    // overwritten by WHDLoad with the default or the specified DebugKey »; WHDLoad 20.1 writes $78 there (read in a private run of the real
    // WHDLoad, 20 December 2026), a code no key of the keyboard sends. Left at the slave's own value (most hold 0), a key code 0 made the slave
    // end the program for debugging (resload_Abort reason 5): Project X SE, Unreal and the Turtles' coin-op game read 0 right after a key, from
    // a serial register their game writes $FF into in its keyboard handshake and reads again on its next keyboard interrupt.
    // A slave older than version 4 has neither this byte nor ws_keyexit: its own data or code is there.
    if (version >= 4) poke(nullptr, slave_area + 30, 0x78);
    // The quit key goes (Arthur, 25 December 2026): the player has a menu of its own, and F10 or Del pressed by mistake ended the game.
    const int unquit = rr_resload_remove_quit_key(&S->rl, (uint32_t)n);
    // A v16+ slave that names a Kickstart in its header gets it at the start of ExpMem before ws_GameLoader, as WHDLoad does
    // (resload_LoadKick serves the older slaves at run time). A 512 KiB image (3.x) goes to the Amiga 1200, or to the Amiga 500 when it
    // is one for a 68000 (the 3.1 for the A500, A600 and A2000, 40.063): the conversion chooses it (amiga_kickstart.py).
    S->rl.exp_mem = exp_base;
    if (rr_resload_load_slave_kickstart(&S->rl) != RR_RESLOAD_RETURN)
        return fail(error, error_size, std::string("Kickstart: ") + S->rl.message);
    const int widened = S->rl.kick_loaded ? widen_name_check(slave_area, (uint32_t)n, exp_base) : 0;

    CPU &cpu = S->amiga->cpu;
    cpu.setSR(0x2000);
    for (int i = 0; i < 8; i++) cpu.setD(i, 0xD0D0D0D0u + 0x01010101u * (uint32_t)i);
    cpu.setA(0, S->resload_table);
    for (int i = 1; i < 7; i++) cpu.setA(i, 0xA0A0A0A0u + 0x01010101u * (uint32_t)i);
    cpu.setA(7, base_mem);
    cpu.setUSP(stack_top - 0x4000);
    jump(cpu, loader);
    set_traps();
    slave_window(slave_area, (uint32_t)n);
    char line[160];
    snprintf(line, sizeof line, "slave v%u flags %04x base %06x exp %06x@%06x slave %06x loader %06x resload %06x\n", version, flags,
             base_mem, exp_size, exp_base, slave_area, loader, S->resload_table);
    S->log += line;
    if (unquit) { snprintf(line, sizeof line, "slave: %d quit key comparison(s) of its own removed\n", unquit); S->log += line; }
    if (widened) { snprintf(line, sizeof line, "slave: %d Kickstart name check(s) widened to the ROM's addresses\n", widened); S->log += line; }
    return true;
}

static std::vector<uint8_t> idle_settled(RrAmigaSession *s);
static int rows_drawn(const RrAmigaSession *s);
static void mark_all_undrawn(const RrAmigaSession *s, int drawn);

// ---- a floppy game ---------------------------------------------------------------------------------------------------------
static constexpr uint32_t CYLINDER_BYTES = 2 * 11 * 512;
static constexpr uint32_t FLOPPY_SLOW_KB = 512;
static constexpr uint64_t FIRE_AFTER = 150, FIRE_FRAMES = 10;     // from the change: the press that answers a request
static constexpr int SWAP_FRAMES = 100;                    // the drive stays empty two seconds: every loader sees the change

static std::vector<uint8_t> track_bytes(FloppyDisk &disk, isize t) {
    auto view = disk.byteView(t);
    return std::vector<uint8_t>(view.data(), view.data() + view.size());
}

// The save file of a disk: disk1.rrdisk, disk2.rrdisk...
static std::string disk_file(size_t index) { return "disk" + std::to_string(index + 1) + ".rrdisk"; }
static fs::path disk_save(const RrAmigaSession *s, size_t index) { return s->save_dir / disk_file(index); }

// The tracks of a disk that are not its original's: read from the drive for the one in it, kept since it went out for the others.
static rr_amiga_disksave::Tracks changed_tracks(const RrAmigaSession *s, size_t index) {
    const GameDisk &game = s->disks[index];
    FloppyDisk *disk = s->amiga->df0.disk.get();
    if (index != s->disk_at || !disk) return game.changed;
    rr_amiga_disksave::Tracks changed;
    for (size_t t = 0; t < game.original.size(); t++) {
        auto now = track_bytes(*disk, (isize)t);
        if (now != game.original[t]) changed[(uint32_t)t] = std::move(now);
    }
    return changed;
}

// The changed tracks as the save file holds them: an AmigaDOS track as its sectors, left out when they are the image's own again.
static rr_amiga_disksave::File to_save(const GameDisk &game, const rr_amiga_disksave::Tracks &tracks) {
    using namespace rr_amiga_disksave;
    File out;
    for (const auto &t : tracks) {
        std::vector<uint8_t> sectors;
        if (!sectors_of(t.second, t.first, sectors)) { out[t.first] = {true, t.second}; continue; }
        const size_t at = (size_t)t.first * SECTORS_BYTES;
        if (at + SECTORS_BYTES > game.size || memcmp(game.image + at, sectors.data(), SECTORS_BYTES)) out[t.first] = {false, std::move(sectors)};
    }
    return out;
}

// And back: the sectors laid out by this core, as the image's are. A track kept as MFM fills the core's own track length, cut or padded
// with empty cells if another core kept it.
static rr_amiga_disksave::Tracks from_save(const GameDisk &game, const rr_amiga_disksave::File &file) {
    using namespace rr_amiga_disksave;
    Tracks out;
    std::vector<uint8_t> image(84 * CYLINDER_BYTES);
    std::copy(game.image, game.image + game.size, image.begin());
    for (const auto &t : file) if (!t.second.mfm) std::copy(t.second.bytes.begin(), t.second.bytes.end(), image.begin() + (ptrdiff_t)(t.first * SECTORS_BYTES));
    ADFFile adf(image.data(), (isize)image.size());
    auto disk = std::make_unique<FloppyDisk>(adf);
    for (const auto &t : file) {
        if (t.first >= game.original.size()) continue;
        std::vector<uint8_t> track = t.second.mfm ? t.second.bytes : track_bytes(*disk, (isize)t.first);
        track.resize(game.original[t.first].size(), 0xAA);
        if (track != game.original[t.first]) out[t.first] = std::move(track);
    }
    return out;
}

// The save file of a disk, written with what the game changed on it; false when it is to be tried again (Slot::write).
static bool write_disk(RrAmigaSession *s, size_t index) {
    GameDisk &disk = s->disks[index];
    if (!disk.slot.write(disk_save(s, index), disk.digest, to_save(disk, changed_tracks(s, index)))) return false;
    if (!disk.slot.held) s->known.files[disk_file(index)] = disk.slot.written;
    return true;
}

// What the game wrote goes to the disk's save file once the drive's motor stops (its save is over), or after five seconds for a game that
// never stops it. The core's own mark of a written disk says whether there is anything to do; it is cleared the same way in every run.
static void keep_disk(RrAmigaSession *s, bool now) {
    FloppyDrive &drive = s->amiga->df0;
    if (s->saves && (now || s->frame % 250 == 0))               // a disk that went out while its file refused the write
        for (size_t n = 0; n < s->disks.size(); n++)
            if (s->disks[n].slot.unsaved && (n != s->disk_at || !drive.disk || !drive.disk->isModified())) write_disk(s, n);
    if (s->saves && !now && s->frame % 250 == 0)
        for (GameDisk &disk : s->disks) s->disks_late += disk.slot.late();
    if (!drive.disk || !drive.disk->isModified()) { s->disk_dirty = 0; return; }
    if (!s->disk_dirty) s->disk_dirty = s->frame;
    if (!now && (drive.isWriting() || (drive.getMotor() && s->frame - s->disk_dirty < 250))) return;
    if (s->saves && !write_disk(s, s->disk_at)) { s->disk_dirty = s->frame; return; }     // tried again later
    drive.disk->setModified(false);
    s->disk_dirty = 0;
}

static bool disks_wait(const RrAmigaSession *s) {
    return s->saves && std::any_of(s->disks.begin(), s->disks.end(), [](const GameDisk &disk) { return disk.slot.unsaved; });
}

// The disk `index` as it is now, ready for the drive: its image with what the game wrote on it.
static std::unique_ptr<FloppyDisk> disk_now(const GameDisk &game) {
    ADFFile image(game.image, (isize)game.size);
    auto disk = std::make_unique<FloppyDisk>(image);
    for (const auto &t : game.changed) std::copy(t.second.begin(), t.second.end(), disk->byteView((isize)t.first).data());
    disk->setModified(false);
    return disk;
}

// The end of a change: the new disk goes in.
static void finish_swap(RrAmigaSession *s) {
    if (!s->disk_wait) return;
    s->disk_wait = 0;
    s->amiga->agnus.rrBeforeSave();                        // no disk event is left held back over the change
    s->amiga->df0.insertDisk(disk_now(s->disks[s->disk_at]), 0);
}

// A state's disk becomes the one in the drive: what is there now is kept first, as when a hand takes it out.
static void leave_disk(RrAmigaSession *s) {
    if (!s->floppy) return;
    finish_swap(s);
    keep_disk(s, true);
    s->disks[s->disk_at].changed = changed_tracks(s, s->disk_at);
}

static bool open_floppy(const RrAmigaGame *game, char *error, size_t error_size) {
    const bool a1200 = S->model == RR_AMIGA_MODEL_A1200;
    if (S->session) return fail(error, error_size, "A floppy game has no multiplayer session.");
    if ((a1200 || S->kick.size() != 0x40000) && S->kick.size() != 0x80000)
        return fail(error, error_size, a1200 ? "A floppy game of the Amiga 1200 needs a Kickstart image of 512 KiB." : "A floppy game needs a Kickstart image (256 or 512 KiB).");
    if (game->disk_count > RR_AMIGA_MAX_DISKS || game->start_disk >= game->disk_count) return fail(error, error_size, "The game has too many disks.");
    for (unsigned n = 0; n < game->disk_count; n++) {
        const uint32_t size = game->disks[n].size;
        if (!game->disks[n].data || size % CYLINDER_BYTES || size < 80 * CYLINDER_BYTES || size > 84 * CYLINDER_BYTES)
            return fail(error, error_size, "The disk image does not have the size of an Amiga double-density disk.");
    }
    S->emu->set(Opt::MEM_SLOW_RAM, a1200 ? 0 : FLOPPY_SLOW_KB);      // a stock Amiga 1200 has its 2 MiB of chip RAM alone
    S->amiga->mem.loadRom(S->kick.data(), (isize)S->kick.size());
    rr_overlay_over = false;                     // the Kickstart shows and hides its ROM at 0 by itself
    S->amiga->powerOn();
    unsigned tries = RR_SAVE_TRIES;              // for all the disks together
    for (unsigned n = 0; n < game->disk_count; n++) {
        S->disks.emplace_back();
        GameDisk &disk = S->disks.back();
        disk.image = game->disks[n].data;
        disk.size = game->disks[n].size;
        auto original = disk_now(disk);
        disk.digest = rr_amiga_disksave::digest(disk.image, disk.size);
        for (isize t = 0; t < original->numTracks(); t++) disk.original.push_back(track_bytes(*original, t));
        if (!S->saves) continue;
        rr_amiga_disksave::File tracks;
        switch (disk.slot.start(disk_save(S, n), disk.digest, tracks, tries)) {
        case rr_amiga_disksave::Start::NONE: break;
        case rr_amiga_disksave::Start::READ: disk.changed = from_save(disk, tracks); break;
        case rr_amiga_disksave::Start::ASIDE: S->known.drop(disk_file(n)); S->log += "a saved disk is damaged or another disk's: set aside\n"; break;
        case rr_amiga_disksave::Start::HELD:
            S->log += "a saved disk is held by another program: the game starts from its original disk and saves nothing on it\n";
            break;
        }
    }
    // A name two disks share says nothing of which one is asked for.
    std::vector<std::string> names;
    for (const auto &disk : S->disks) names.push_back(volume_name(disk.image, disk.size));
    for (const auto &name : names) S->volumes.push_back(std::count(names.begin(), names.end(), name) == 1 ? name : "");
    S->disk_at = game->start_disk;
    S->amiga->df0.insertDisk(disk_now(S->disks[S->disk_at]), 0);
    if (!S->amiga->df0.disk) return fail(error, error_size, "The disk could not be inserted.");
    S->amiga->run();
    S->amiga->controlPort1.setDevice(ControlPortDevice::MOUSE);
    S->amiga->controlPort2.setDevice(ControlPortDevice::JOYSTICK);
    S->host = RrResloadHost{};
    S->host.read8 = peek;
    S->host.write8 = poke;
    rr_resload_init(&S->rl, &S->host, 0, 0, 0);
    vamiga::moira::rr_moira_trap_base = vamiga::moira::rr_moira_trap_size = 0;
    // Counted apart like an install's Kickstart, at its ROM addresses (in_kickstart); a 256 KiB image's mirror below them is not.
    S->kick_size = (uint32_t)S->kick.size();
    S->kick_base = 0x1000000u - S->kick_size;
    return true;
}

extern "C" RrAmigaSession *rr_amiga_open(const RrAmigaGame *game, char *error, size_t error_size) {
    if (S) { fail(error, error_size, "One Amiga session per process."); return nullptr; }
    if (game->model != RR_AMIGA_MODEL_A500 && game->model != RR_AMIGA_MODEL_A1200) { fail(error, error_size, "Unknown Amiga model."); return nullptr; }
    S = new RrAmigaSession;
    S->ntsc = game->ntsc != 0;
    S->floppy = game->disk_count != 0;
    for (unsigned n = 0; n < game->disk_cue_count && n < RR_AMIGA_MAX_DISK_CUES; n++) {
        const RrAmigaDiskCue &cue = game->disk_cues[n];
        if (cue.disk < game->disk_count) S->disk_cues.push_back({cue.picture != 0, cue.value, cue.disk, cue.press != 0, 0});
        S->cue_pictures = S->cue_pictures || cue.picture;
    }
    S->auto_disk = game->disk_count > 1 && !game->manual_disks;
    S->no_keyboard = S->floppy;      // no WHDLoad under a game on its own disks: its keyboard interrupt is its own business
    S->model = game->model;
    for (unsigned i = 0; i < game->file_count; i++) {
        S->files[lower(game->files[i].name)] = std::vector<uint8_t>(game->files[i].data, game->files[i].data + game->files[i].size);
        S->display[lower(game->files[i].name)] = game->files[i].name;
    }
    if (game->kickstart && game->kickstart_size) S->kick.assign(game->kickstart, game->kickstart + game->kickstart_size);
    S->session = game->session != 0;
    if (S->session) {
        // A session: this player's own saves go into the session's memory (the overlay, in name order), never back to the folder during
        // the match. The host plays on them, and a guest's are replaced by the host's before the match (rr_amiga_session_save_put); one
        // that does not fit is left out, and the boot digest tells two different saves apart. The folder is kept for the host's write
        // back at the match's clean end (rr_amiga_session_save_commit); `saves` stays false, so nothing else writes there.
        S->overlay.assign(OVERLAY_CAP, 0);
        std::map<std::string, std::vector<uint8_t>> own;
        std::error_code ec;
        const fs::path folder = game->save_dir && *game->save_dir ? upath(game->save_dir) : fs::path();
        S->save_dir = folder;
        if (!folder.empty())
            S->folder_gone = !rr_amiga_savefile::read_folder(folder, [&](const fs::path &file, std::vector<uint8_t> &&bytes, bool held) {
                const std::string key = lower(utf8(fs::relative(file, folder)));
                if (held) { S->held_files.insert(key); S->held_refused = 1; }
                else own[key] = std::move(bytes);
            });
        if (S->folder_gone) S->held_refused = 1;
        for (auto &f : own)
            if (rr_amiga_savefile::inside_folder(f.first)) overlay_put(f.first, f.second.data(), (uint32_t)f.second.size(), false);
    } else if (game->save_dir && *game->save_dir) {
        S->saves = true;
        S->save_dir = upath(game->save_dir);
        // A held file is not an empty one: the game reads the install's own file (or none), and what it saves there stays in memory.
        S->folder_gone = !rr_amiga_savefile::read_folder(S->save_dir, [&](const fs::path &file, std::vector<uint8_t> &&bytes, bool held) {
            const std::string key = lower(utf8(fs::relative(file, S->save_dir)));
            if (held) { if (!rr_amiga_savefile::system_file(key)) { S->held_files.insert(key); S->held_refused = 1; } }
            else { S->known.put(key, bytes); S->files[key] = std::move(bytes); }
        });
        if (S->folder_gone) S->held_refused = 1;
    }
    try {
        // The chip RAM the install's BaseMem needs (512 KiB, or 1 MiB, or 2 MiB above it), read before the machine is configured.
        uint32_t chip_kb = 512, fast_kb = 0;
        if (!S->floppy) {
            const uint8_t *b = game->slave; size_t n = game->slave_size;
            auto be32 = [&](size_t o) -> uint32_t { return o + 4 <= n ? (uint32_t)b[o] << 24 | (uint32_t)b[o + 1] << 16 | (uint32_t)b[o + 2] << 8 | b[o + 3] : 0; };
            size_t q = 4; while (be32(q) && q < n) q += 4 + 4 * (size_t)be32(q); q += 4;
            uint32_t f = be32(q + 4), l = be32(q + 8); q += 12 + 4 * (size_t)(l - f + 1) + 8;
            if (be32(q + 16) > 0x80000) chip_kb = be32(q + 16) > 0x100000 ? 2048 : 1024;
            uint32_t version = be32(q + 12) >> 16;
            int32_t exp_mem = version >= 8 ? (int32_t)be32(q + 32) : 0;
            uint32_t exp_size = exp_mem < 0 ? (uint32_t)-exp_mem : (uint32_t)exp_mem;
            if (exp_in_fast(exp_size, S->model)) fast_kb = std::min<uint32_t>((exp_size + 0xFFFF) & ~0xFFFFu, FAST_MAX) / 1024;
        }
        S->emu = new Emulator;
        S->emu->initialize();
        if (S->model == RR_AMIGA_MODEL_A1200) {
            // vAmiga's A1200 scheme sets the CPU, the chips, the 32-bit bus, the bank map (since v5.1) and the chip RAM. An A1200 always
            // has 2 MiB of chip RAM.
            S->emu->set(ConfigScheme::A1200_2MB);
            chip_kb = 2048;
        } else {
            S->emu->set(ConfigScheme::A500_ECS_1MB);
        }
        S->emu->set(Opt::AMIGA_VIDEO_FORMAT, S->ntsc ? (i64)TV::NTSC : (i64)TV::PAL);
        // No battery clock (1.7.7): neither a stock Amiga 500 nor a stock Amiga 1200 has one, and vAmiga's (an OKI chip by default) reads the
        // host's time, so a game or a Kickstart that read it would see another value in the reference run and in the native one.
        S->emu->set(Opt::RTC_MODEL, (i64)RTCRevision::NONE);
        S->emu->set(Opt::MEM_SLOW_RAM, SLOW_SIZE / 1024);
        S->emu->set(Opt::MEM_CHIP_RAM, chip_kb);
        // The chipset's collision detection is always there on a real Amiga (CLXCON/CLXDAT: sprite-sprite, sprite-playfield and
        // playfield-playfield); vAmiga ships it off for speed, so a game that reads CLXDAT would never see a collision.
        S->emu->set(Opt::DENISE_CLX_SPR_SPR, 1);
        S->emu->set(Opt::DENISE_CLX_SPR_PLF, 1);
        S->emu->set(Opt::DENISE_CLX_PLF_PLF, 1);
        S->emu->set(Opt::LA_CONNECT, 0);                    // vAmiga's logic analyzer, a debugging recorder: it changes nothing in the machine
        if (fast_kb) S->emu->set(Opt::MEM_FAST_RAM, fast_kb);
        S->emu->set(Opt::MON_PALETTE, (i64)Palette::RGB);   // plain 4-bit to 8-bit colours, no monitor model
        S->emu->set(Opt::MEM_RAM_INIT_PATTERN, (i64)RamInitPattern::ALL_ZEROES);
        S->emu->set(Opt::AUD_ASR, 0);                       // a fixed sample rate: the sound does not follow the host's clock
        // A session's snapshot leaves the ROM out (512 KiB of our boot ROM, the same on every seat and never written; the player's
        // Kickstart lives in ExpMem, in slow RAM, which the snapshot keeps): one snapshot a frame on the rollback tier copies less.
        if (S->session) S->emu->set(Opt::MEM_SAVE_ROMS, false);
        // The texture in the host's own order (0xAARRGGBB): the palette is packed once in that order, and the picture's copy moves
        // texels without swapping red and blue in each pixel. Setting it repacks the palette (Host::setOption, updateRGBA).
        S->emu->set(Opt::HOST_TEX_FORMAT, (i64)TexFormat::ARGB);
        S->amiga = &S->emu->rrMain();
        slave_window(0, 0);                                 // enter_slave says otherwise: a floppy game has neither a slave nor WHDLoad
        vamiga::moira::rr_moira_whdload_keyboard = false;
#ifdef RR_AMIGA_NATIVE
        rr_amiga_run_flags = S->amiga->rrRunFlags();
        rr_amiga_native_total = rr_amiga_translated_total = rr_amiga_swept_total = rr_amiga_learned_total = rr_amiga_walked_total = rr_amiga_kick_total = 0;
        for (unsigned n = 0; n < rr_amiga_blit_shape_count; n++)
            S->blit[(uint32_t)rr_amiga_blit_shapes[n].con0 << 16 | rr_amiga_blit_shapes[n].con1].run = rr_amiga_blit_shapes[n].run;
#endif
        rr_blit_begin = blit_begin;
        rr_blit_left_midway = 0;
        S->amiga->audioPort.setSampleRate((double)RR_AMIGA_AUDIO_RATE);
        if (S->floppy) {
            if (!open_floppy(game, error, error_size)) return nullptr;
        } else {
            auto rom = boot_rom();
            S->amiga->mem.loadRom(rom.data(), (isize)rom.size());
            rr_overlay_over = false;
            S->amiga->powerOn();
            S->amiga->run();
            S->amiga->keyboard.rrHandshakeOver();   // as on a machine long up: its power-up codes do not reach the game (amiga_vamiga.py)
            S->amiga->controlPort1.setDevice(ControlPortDevice::MOUSE);
            S->amiga->controlPort2.setDevice(ControlPortDevice::JOYSTICK);
            // The boot ROM quiets the machine, to its end: the Amiga 1200's first frame ends two instructions after the power-on, so one frame
            // left its CIAs and its Blitter as a reset does (found on 13 December 2026: Virtual Karting waits for CIA-A's counter).
            for (int n = 0; n < 4 && (S->amiga->cpu.getPC() & 0xFFFFFFu) != boot_end; n++) {
                try { S->amiga->computeFrame(); } catch (StateChangeException &) {}
            }
            if ((S->amiga->cpu.getPC() & 0xFFFFFFu) != boot_end) { fail(error, error_size, "The Amiga machine's boot program did not end."); return nullptr; }
            rr_overlay_over = true;
            S->amiga->audioPort.stream.clear(SamplePair{0, 0});
            if (!enter_slave(game, error, error_size)) return nullptr;
        }
    } catch (std::exception &e) {
        fail(error, error_size, std::string("The Amiga machine could not start: ") + e.what());
        return nullptr;
    }
    S->lines = S->ntsc ? RR_AMIGA_PICTURE_LINES_NTSC : RR_AMIGA_PICTURE_LINES_PAL;
    S->rows = S->lines;
    S->picture.assign((size_t)RR_AMIGA_PICTURE_WIDTH * RR_AMIGA_PICTURE_MAX_ROWS, 0xFF000000u);
    mark_all_undrawn(S, rows_drawn(S));
    S->idle = idle_settled(S);
    // A session's machine starts as a snapshot's load leaves it (vAmiga's empty hard drives describe themselves again after a load,
    // which changes the bytes of their state): the same state whether a seat has rolled back yet or not.
    if (S->session) {
        std::vector<uint8_t> once(rr_amiga_snap_bound(S));
        const size_t n = rr_amiga_snap_save(S, once.data(), once.size());
        if (!n || !rr_amiga_snap_load(S, once.data(), n)) { fail(error, error_size, "The Amiga machine could not start a session."); return nullptr; }
    }
    return S;
}

// The changes of a joystick's held bits since `was`, as vAmiga's actions (each action also plugs the joystick into its port).
static bool joystick_actions(Joystick &joy, unsigned was, unsigned bits) {
    bool acted = false;
    auto axis = [&](unsigned minus, unsigned plus, GamePadAction pull_minus, GamePadAction pull_plus, GamePadAction release) {
        int before = (was & plus ? 1 : 0) - (was & minus ? 1 : 0), after = (bits & plus ? 1 : 0) - (bits & minus ? 1 : 0);
        if (before == after) return;
        joy.trigger(after < 0 ? pull_minus : after > 0 ? pull_plus : release);
        acted = true;
    };
    axis(RR_AMIGA_JOY_LEFT, RR_AMIGA_JOY_RIGHT, GamePadAction::PULL_LEFT, GamePadAction::PULL_RIGHT, GamePadAction::RELEASE_X);
    axis(RR_AMIGA_JOY_UP, RR_AMIGA_JOY_DOWN, GamePadAction::PULL_UP, GamePadAction::PULL_DOWN, GamePadAction::RELEASE_Y);
    if ((bits ^ was) & RR_AMIGA_JOY_FIRE) joy.trigger(bits & RR_AMIGA_JOY_FIRE ? GamePadAction::PRESS_FIRE : GamePadAction::RELEASE_FIRE);
    if ((bits ^ was) & RR_AMIGA_JOY_FIRE2) joy.trigger(bits & RR_AMIGA_JOY_FIRE2 ? GamePadAction::PRESS_FIRE2 : GamePadAction::RELEASE_FIRE2);
    // A CD32 pad's five other buttons: held as given (no vAmiga action, so nothing is plugged here: rr_amiga_joystick2).
    if ((bits ^ was) & RR_AMIGA_JOY_CD32) {
        const bool held[5] = {(bits & RR_AMIGA_JOY_YELLOW) != 0, (bits & RR_AMIGA_JOY_GREEN) != 0, (bits & RR_AMIGA_JOY_FORWARD) != 0,
                              (bits & RR_AMIGA_JOY_REVERSE) != 0, (bits & RR_AMIGA_JOY_PLAY) != 0};
        joy.rrSetCd32Held(held);
    }
    return acted || ((bits ^ was) & (RR_AMIGA_JOY_FIRE | RR_AMIGA_JOY_FIRE2));
}

extern "C" void rr_amiga_joystick(RrAmigaSession *s, unsigned bits) {
    joystick_actions(s->amiga->controlPort2.joystick, s->joy, bits);
    s->joy = bits;
}

// Port 1 follows the device used last, as vAmiga's ports do by themselves; a forced mode keeps the other device's input away from it.
extern "C" void rr_amiga_mouse(RrAmigaSession *s, int dx, int dy, int left, int right) {
    if (s->port1_mode != RR_AMIGA_PORT1_JOYSTICK) {
        auto &mouse = s->amiga->controlPort1.mouse;
        if (dx || dy) mouse.setDxDy((double)dx, (double)dy);
        if (!left != !s->mouse_left) mouse.trigger(left ? GamePadAction::PRESS_LEFT : GamePadAction::RELEASE_LEFT);
        if (!right != !s->mouse_right) mouse.trigger(right ? GamePadAction::PRESS_RIGHT : GamePadAction::RELEASE_RIGHT);
        if (dx || dy || !left != !s->mouse_left || !right != !s->mouse_right) s->port1_joystick = 0;
    }
    s->mouse_left = left != 0; s->mouse_right = right != 0;
}

extern "C" void rr_amiga_joystick2(RrAmigaSession *s, unsigned bits) {
    if (s->port1_mode != RR_AMIGA_PORT1_MOUSE) {
        if (joystick_actions(s->amiga->controlPort1.joystick, s->joy2, bits)) s->port1_joystick = 1;
        // A press of a CD32 pad's five other buttons is a use of the pad too, though no action of vAmiga's plugs it in; letting one go is
        // none, so a click of the mouse in that very frame keeps the port.
        if (bits & ~s->joy2 & RR_AMIGA_JOY_CD32) { s->amiga->controlPort1.setDevice(ControlPortDevice::JOYSTICK); s->port1_joystick = 1; }
    }
    s->joy2 = bits;
}

extern "C" void rr_amiga_port1_mode(RrAmigaSession *s, int mode) {
    if (mode < RR_AMIGA_PORT1_FOLLOW || mode > RR_AMIGA_PORT1_JOYSTICK) mode = RR_AMIGA_PORT1_FOLLOW;
    const int joystick = mode == RR_AMIGA_PORT1_FOLLOW ? s->port1_joystick : mode == RR_AMIGA_PORT1_JOYSTICK;
    // What both devices hold is let go while the mode before still lets it through: the new one could keep the release away from the
    // port, and the button would stay down there. A device still held is pressed again by the next frame's inputs.
    rr_amiga_mouse(s, 0, 0, 0, 0);
    rr_amiga_joystick2(s, 0);
    s->port1_mode = mode;
    s->amiga->controlPort1.setDevice(joystick ? ControlPortDevice::JOYSTICK : ControlPortDevice::MOUSE);
    s->port1_joystick = joystick;
}

// vAmiga's CPU_OVERCLOCKING for the session's factor: its A1200 scheme sets 2 (the 68EC020's 14 MHz, twice the 68000's 7 MHz, which
// is 0, no overclocking); x2 and x4 multiply the model's own clock (A500: 2 and 4, 14 and 28 MHz; A1200: 4 and 8, 28 and 56 MHz).
static void apply_cpu_factor(RrAmigaSession *s) {
    const long base = s->model == RR_AMIGA_MODEL_A1200 ? 2 : 1;
    const long value = s->cpu_factor == 1 ? (s->model == RR_AMIGA_MODEL_A1200 ? 2 : 0) : base * s->cpu_factor;
    if (s->amiga->cpu.getOption(Opt::CPU_OVERCLOCKING) == value) return;
    s->amiga->cpu.resyncOverclockedCpu();   // the CPU's sub-cycle debt is settled at the old factor first
    s->emu->set(Opt::CPU_OVERCLOCKING, value);
}

extern "C" void rr_amiga_cpu_factor(RrAmigaSession *s, int factor) {
    s->cpu_factor = factor == 2 || factor == 4 ? factor : 1;
    apply_cpu_factor(s);
}

extern "C" int rr_amiga_port1_device(RrAmigaSession *s) {
    return s->port1_joystick;
}

extern "C" void rr_amiga_cd32_pad(RrAmigaSession *s, int on) {
    s->amiga->controlPort1.joystick.rrCd32 = on != 0;
    s->amiga->controlPort2.joystick.rrCd32 = on != 0;
}

extern "C" void rr_amiga_keys(RrAmigaSession *s, const uint8_t held[128]) {
    for (unsigned k = 0; k < 128; k++) {
        if (!held[k] == !s->keys[k]) continue;
        // WHDLoad sets CIAICRF_SP in CIA-A's interrupt mask on each interrupt, unless WHDLF_NoKbd (its autodoc, "cias"), and older
        // ones left AmigaOS's mask: a game that takes the machine over with a level 2 handler may never enable it itself (Pinball
        // Dreams). Here it is set when a key changes, the only moment it can matter: a route without a key sees no difference.
        if (!s->no_keyboard) s->amiga->ciaA.poke(0x0D, 0x88);
        if (held[k]) s->amiga->keyboard.press((KeyCode)k); else s->amiga->keyboard.release((KeyCode)k);
        s->keys[k] = held[k] ? 1 : 0;
    }
}

// The mean of two ARGB pixels, channel by channel (the alpha of two opaque pixels stays opaque).
static inline uint32_t mean_pixel(uint32_t a, uint32_t b) { return (a & b) + (((a ^ b) & 0xFEFEFEFEu) >> 1); }

// An interlaced frame (LACE): `field` (this frame's lines, `lof` its long-frame bit) and the field held from the frame just before, of the other
// parity, become one picture of twice the lines: the long field's line y on row 2y, the short field's on row 2y + 1. A field with no partner
// (the first interlaced frame, two fields of one parity, a frame missed) is shown alone, each line on two rows. The display only: the machine
// draws its fields as it does; the picture the player shows (and the trace hashes) is the woven one, the same in every run.
//
// Motion (1.7.7, Arthur's go of 15 November 2026): the two fields are 1/50 s apart, so where the screen moves the woven picture combs
// (Pinball Illusions' interlaced table, scrolling). The field of this parity two frames back (`prior`) tells where: a pixel of this field
// equal to the same pixel two frames back is still. A row of the held field is kept where this field's lines above and below it are still
// at that column (a still screen is the plain weave, every detail of both fields), and is replaced by their mean where they moved. Each
// field keeps its own rows, so a moving area does not jump by a line. Display only; nothing here is read back by the machine.
static void weave(RrAmigaSession *s, std::vector<uint32_t> &&field, int lof) {
    const size_t w = RR_AMIGA_PICTURE_WIDTH;
    const bool pair = s->held_lof >= 0 && s->held_lof != lof && s->held_frame + 1 == s->frame && s->held.size() == field.size();
    const bool known = pair && s->prior_lof == lof && s->prior_frame + 2 == s->frame && s->prior.size() == field.size();
    const uint32_t *top = pair ? (lof ? field.data() : s->held.data()) : field.data();
    const uint32_t *bottom = pair ? (lof ? s->held.data() : field.data()) : field.data();
    for (int y = 0; y < s->lines; y++) {
        memcpy(s->picture.data() + (size_t)(2 * y) * w, top + (size_t)y * w, w * sizeof(uint32_t));
        memcpy(s->picture.data() + (size_t)(2 * y + 1) * w, bottom + (size_t)y * w, w * sizeof(uint32_t));
    }
    if (known) {
        const uint32_t *now = field.data(), *before = s->prior.data();
        for (int y = 0; y < s->lines; y++) {
            // The held field's line y: row 2y + 1 between this field's lines y and y + 1 (this field long), or row 2y between y - 1 and y.
            const int a = lof ? y : std::max(y - 1, 0), b = lof ? std::min(y + 1, s->lines - 1) : y;
            const uint32_t *na = now + (size_t)a * w, *nb = now + (size_t)b * w, *ba = before + (size_t)a * w, *bb = before + (size_t)b * w;
            uint32_t *out = s->picture.data() + (size_t)(lof ? 2 * y + 1 : 2 * y) * w;
            for (size_t x = 0; x < w; x++)
                if (na[x] != ba[x] || nb[x] != bb[x]) out[x] = mean_pixel(na[x], nb[x]);
        }
    }
    s->rows = 2 * s->lines;
    s->prior = std::move(s->held);
    s->prior_lof = s->held_lof;
    s->prior_frame = s->held_frame;
    s->held = std::move(field);
    s->held_lof = lof;
    s->held_frame = s->frame;
}

static void disk_auto(RrAmigaSession *s);

// The digest of the picture shown, as the trace gives it (rr_amiga_frame_info).
static uint64_t picture_digest(const RrAmigaSession *s) {
    return rr_wide_digest(1469598103934665603ull, s->picture.data(), (size_t)RR_AMIGA_PICTURE_WIDTH * s->rows * sizeof(uint32_t));
}

static bool disk_read_now(RrAmigaSession *s) {
    return s->amiga->paula.diskController.getState() == DriveDmaState::READ && s->amiga->df0.disk && s->amiga->df0.isSelected();
}

// Whether this frame was one of a loading that shows nothing (rr_amiga_loading).
static void note_loading(RrAmigaSession *s) {
    if (!s->floppy || !rr_loading_busy(&s->loading, s->frame, s->disk_wait || disk_read_now(s))) return;
    rr_loading_note(&s->loading, picture_digest(s), rr_loading_sounds(s->pcm.data(), s->pcm.size()));
}
extern "C" int rr_amiga_loading(const RrAmigaSession *s) { return s->loading.now; }
extern "C" unsigned long long rr_amiga_loading_frames(const RrAmigaSession *s) { return s->loading.count; }

// The lines a frame does not draw. A screen of 262 or 263 lines (60 Hz, chosen by the game through BEAMCON0) ends above our 280th row, and vAmiga leaves
// the rest of its texture as it was: its empty checkerboard, or the line of an older frame (it draws in eight textures in turn), which a quick
// state does not bring back (Fury of the Furries, 27 December 2026: another picture one frame in eight after F9). So each row the picture reads
// is marked once read, by a first pixel no drawn line has (a drawn one is opaque); a row still marked at the next reading was not drawn: black.
static constexpr uint32_t UNDRAWN = 0;
static void mark_undrawn(const RrAmigaSession *s, const Texture &tex, int from = 0) {
    uint32_t *px = (uint32_t *)tex.pixels.ptr + (size_t)(s->ntsc ? FIRST_LINE_NTSC : FIRST_LINE_PAL) * Tex::width + FIRST_TEXEL;
    for (int y = from; y < s->lines; y++) px[(size_t)y * Tex::width] = UNDRAWN;
}
static void mark_all_undrawn(const RrAmigaSession *s, int drawn) {      // the next picture's first `drawn` rows apart
    for (isize n = 1; n < RUN_BEHIND_FRAMES + 2; n++) mark_undrawn(s, s->amiga->denise.pixelEngine.getStableBuffer(1 - n));
    mark_undrawn(s, s->amiga->denise.pixelEngine.getWorkingBuffer(), drawn);
}

extern "C" int rr_amiga_frame(RrAmigaSession *s) {
    if (!s->error.empty()) return -1;
    if (s->press_at && s->frame >= s->press_at) {          // the answer to a request that waits for fire
        if (s->frame < s->press_at + FIRE_FRAMES) rr_amiga_joystick(s, s->joy | RR_AMIGA_JOY_FIRE);
        else { if (s->trial) rr_amiga_joystick(s, s->joy & ~(unsigned)RR_AMIGA_JOY_FIRE); s->press_at = 0; }
    }
    Amiga &amiga = *s->amiga;
    CPU &cpu = amiga.cpu;
    bool done = false;
    uint32_t regs[16];
    try {
        while (!done) {
            try {
                amiga.computeFrame();
                done = true;
            } catch (StateChangeException &) {
                uint32_t pc = cpu.getPC();
                if (pc < s->resload_table || pc >= s->resload_table + 4 * RR_RESLOAD_ENTRIES) { s->error = "The CPU stopped outside the resload table."; return -1; }
                for (int i = 0; i < 8; i++) { regs[i] = cpu.getD(i); regs[8 + i] = cpu.getA(i); }
                uint32_t offset = pc - s->resload_table;
                int status = rr_resload_call(&s->rl, offset, regs);
                s->calls++;
                char line[160];
                snprintf(line, sizeof line, "%llu %02X %s d0=%08X d1=%08X a0=%06X a1=%06X\n", (unsigned long long)s->frame, offset,
                         status == RR_RESLOAD_RETURN ? "ok" : status == RR_RESLOAD_ABORT ? "abort" : "refused", regs[0], regs[1], regs[8], regs[9]);
                s->log += line;
                if (status != RR_RESLOAD_RETURN) {
                    s->error = s->rl.message[0] ? s->rl.message : "resload call refused";
                    s->quit = status == RR_RESLOAD_ABORT && s->rl.abort_reason[0] == 0xFFFFFFFFu;
                    return -1;
                }
                for (int i = 0; i < 7; i++) { cpu.setD(i, regs[i]); cpu.setA(i, regs[8 + i]); }
                cpu.setD(7, regs[7]);
                uint16_t sr = cpu.getSR() & ~0x000Fu;
                if (regs[0] & 0x80000000u) sr |= 0x8;
                if (!regs[0]) sr |= 0x4;
                cpu.setSR(sr);
                uint32_t sp = cpu.getA(7), ret = peek32(sp);
                cpu.setA(7, sp + 4);
                jump(cpu, ret);
            }
        }
    } catch (std::exception &e) {
        s->error = std::string("The Amiga machine stopped: ") + e.what();
        return -1;
    }
    s->frame++;
    if (s->floppy) {
        keep_disk(s, false);
        if (s->disk_wait == 1) finish_swap(s);
        else if (s->disk_wait) s->disk_wait--;
    }
    if (s->trial) {                                        // a frame that will be taken back: nobody sees it or hears it
        Message m; std::exception_ptr e;
        while (amiga.msgQueue.get(m, e)) {}
        amiga.audioPort.stream.clear();
        mark_undrawn(s, amiga.denise.pixelEngine.getStableBuffer());
        return 0;
    }
    // The display window of the frames just run: vAmiga's viewport tracking posts the widest DIWSTRT/DIWSTOP of a frame when it
    // changes. Only read here, never written: the guest is not touched. The queue is drained so it never fills.
    {
        Message m; std::exception_ptr e;
        while (amiga.msgQueue.get(m, e)) if (m.type == Msg::VIEWPORT) note_viewport(s, m.viewport);
    }
    // The sound of this frame, all of it (the stream is never drained below what was made: no underflow handling).
    auto &stream = amiga.audioPort.stream;
    size_t count = (size_t)stream.count();
    s->pcm.resize(count * 2);
    if (count) {
        std::vector<float> f(count * 2);
        isize got = amiga.audioPort.copyInterleaved(f.data(), (isize)count);
        s->pcm.resize((size_t)got * 2);
        for (size_t i = 0; i < (size_t)got * 2; i++) {
            float v = f[i] * 32767.0f;
            s->pcm[i] = (int16_t)(v > 32767.0f ? 32767 : v < -32768.0f ? -32768 : (int)v);
        }
    }
    // The picture: hires pixels of the overscan window, one row per line.
    const Texture &tex = amiga.denise.pixelEngine.getStableBuffer();
    const uint32_t *px = (const uint32_t *)tex.pixels.ptr;
    int first = s->ntsc ? FIRST_LINE_NTSC : FIRST_LINE_PAL;
    const bool lace = amiga.denise.lace();
    // Without LACE the field is the picture; with it, the field goes to a buffer of its own first (woven below).
    std::vector<uint32_t> field;
    if (lace) field.resize((size_t)RR_AMIGA_PICTURE_WIDTH * s->lines);
    for (int y = 0; y < s->lines; y++) {
        const uint32_t *row = px + (size_t)(first + y) * Tex::width + FIRST_TEXEL;
        uint32_t *out = (lace ? field.data() : s->picture.data()) + (size_t)y * RR_AMIGA_PICTURE_WIDTH;
        // One hires pixel per Texel (its first half); the texture is ARGB already (HOST_TEX_FORMAT above), the alpha is opaque.
        if (row[0] == UNDRAWN) std::fill_n(out, RR_AMIGA_PICTURE_WIDTH, 0xFF000000u);
        else for (int x = 0; x < RR_AMIGA_PICTURE_WIDTH; x++) out[x] = 0xFF000000u | row[2 * x];
    }
    mark_undrawn(s, tex);
    if (!lace) {
        s->rows = s->lines;
        s->held_lof = -1;              // a screen without LACE ends what was held: no stale field joins a later interlaced one
        s->held.clear();
        s->prior_lof = -1;
        s->prior.clear();
        note_loading(s);
        if (s->auto_disk && !s->trial) disk_auto(s);
        return s->error.empty() ? 0 : -1;
    }
    weave(s, std::move(field), tex.lof ? 1 : 0);
    note_loading(s);
    if (s->auto_disk && !s->trial) disk_auto(s);
    return s->error.empty() ? 0 : -1;
}

extern "C" const char *rr_amiga_error(const RrAmigaSession *s) { return s->error.c_str(); }
extern "C" int rr_amiga_quit(const RrAmigaSession *s) { return s->quit; }

extern "C" void rr_amiga_finish(RrAmigaSession *s) {
    if (!s->floppy) return;
    unsigned tries = RR_SAVE_TRIES;
    do keep_disk(s, true); while (disks_wait(s) && rr_save_again(&tries));
    if (disks_wait(s)) fprintf(stderr, "What the game wrote on a disk could not be saved: another program holds its file.\n");
}
extern "C" unsigned rr_amiga_saves_late(const RrAmigaSession *s) { return s->disks_late; }
extern "C" int rr_amiga_saves_mark(RrAmigaSession *s, uint64_t *mark) {
    bool held = s->folder_gone || !s->held_files.empty();
    for (const GameDisk &disk : s->disks) held |= disk.slot.held;
    if (held) return 0;
    if (s->floppy) keep_disk(s, true);
    *mark = s->known.mark();
    return 1;
}

extern "C" unsigned rr_amiga_saves_refused(const RrAmigaSession *s) {
    unsigned refused = s->held_refused;
    for (const GameDisk &disk : s->disks) refused += disk.slot.refused;
    return refused;
}
extern "C" unsigned rr_amiga_disk_count(const RrAmigaSession *s) { return (unsigned)s->disks.size(); }
extern "C" int rr_amiga_disk_changing(const RrAmigaSession *s) { return s->disk_wait != 0; }
extern "C" unsigned rr_amiga_disk_index(const RrAmigaSession *s) { return (unsigned)s->disk_at; }

extern "C" int rr_amiga_drive_cylinder(const RrAmigaSession *s) {
    const FloppyDrive &drive = s->amiga->df0;
    return s->floppy && drive.disk && drive.getMotor() ? (int)drive.currentCyl() : -1;
}

extern "C" int rr_amiga_insert_disk(RrAmigaSession *s, unsigned index) {
    if (!s->floppy || index >= s->disks.size() || s->disk_wait) return -1;
    if (index == s->disk_at) return 0;
    leave_disk(s);
    s->amiga->agnus.rrBeforeSave();
    s->amiga->df0.ejectDisk(0);
    s->disk_dirty = 0;
    s->disk_at = index;
    s->disk_wait = SWAP_FRAMES;
    s->watch.restart(s->frame, 500);        // the player's own change, or one just made: time for the game to see it
    return 0;
}

extern "C" void rr_amiga_set_alive(RrAmigaSession *s, void (*alive)(void)) { s->alive = alive; }
extern "C" unsigned rr_amiga_disk_auto_refused(const RrAmigaSession *s, int cued) { return s->auto_refused[cued != 0]; }
extern "C" unsigned rr_amiga_disk_auto_change(const RrAmigaSession *s, unsigned n, uint64_t *frame, unsigned *index, int *press) {
    if (n < s->auto_changes.size()) { *frame = s->auto_changes[n].frame; *index = s->auto_changes[n].disk; *press = s->auto_changes[n].press; }
    return (unsigned)s->auto_changes.size();
}

extern "C" int rr_amiga_disk(const RrAmigaSession *s, unsigned *changed, uint64_t *digest) {
    if (!s->floppy) return 0;
    *changed = 0;
    *digest = rr_amiga_disksave::digest(nullptr, 0);
    for (size_t n = 0; n < s->disks.size(); n++) {
        const auto tracks = changed_tracks(s, n);
        *changed += (unsigned)tracks.size();
        for (size_t t = 0; t < s->disks[n].original.size(); t++) {
            const auto written = tracks.find((uint32_t)t);
            const auto &now = written == tracks.end() ? s->disks[n].original[t] : written->second;
            *digest = rr_amiga_disksave::digest(now.data(), now.size(), *digest);
        }
    }
    return 1;
}

extern "C" int rr_amiga_kickstart(const RrAmigaSession *s, uint32_t *size, uint16_t *crc16) {
    if (!s->kick_size) return 0;
    *size = s->kick_size; *crc16 = s->floppy ? rr_resload_crc16(&s->rl, s->kick_base, s->kick_size) : s->rl.kick_crc;
    return 1;
}
extern "C" uint64_t rr_amiga_kickstart_interpreted_count(const RrAmigaSession *s) { return s->kick_interpreted; }
extern "C" uint64_t rr_amiga_kickstart_native_count(const RrAmigaSession *) {
#ifdef RR_AMIGA_NATIVE
    return rr_amiga_kick_total;
#else
    return 0;
#endif
}

extern "C" int rr_amiga_viewport(const RrAmigaSession *s, int *x, int *y, int *w, int *h) {
    if (!s->view_seen) return 0;
    *x = s->view[0]; *y = s->view[1]; *w = s->view[2] - s->view[0]; *h = s->view[3] - s->view[1];
    return 1;
}

extern "C" const uint32_t *rr_amiga_picture(const RrAmigaSession *s, int *width, int *height) {
    *width = RR_AMIGA_PICTURE_WIDTH; *height = s->rows;
    return s->picture.data();
}

extern "C" size_t rr_amiga_audio(RrAmigaSession *s, int16_t *pcm, size_t capacity_frames) {
    size_t n = std::min(capacity_frames, s->pcm.size() / 2);
    memcpy(pcm, s->pcm.data(), n * 2 * sizeof(int16_t));
    s->pcm.erase(s->pcm.begin(), s->pcm.begin() + (ptrdiff_t)(n * 2));
    return n;
}

static uint64_t fnv(uint64_t h, const void *data, size_t n) {
    const uint8_t *p = (const uint8_t *)data;
    for (size_t i = 0; i < n; i++) { h ^= p[i]; h *= 1099511628211ull; }
    return h;
}

extern "C" uint64_t rr_amiga_frame_count(const RrAmigaSession *s) { return s->frame; }

extern "C" void rr_amiga_frame_seen(const RrAmigaSession *s, RrAmigaFrameInfo *info) {
    Amiga &amiga = *s->amiga;
    memset(info, 0, sizeof *info);
    info->frame = s->frame;
    info->pc = amiga.cpu.getPC(); info->sr = amiga.cpu.getSR();
    for (int i = 0; i < 8; i++) { info->d[i] = amiga.cpu.getD(i); info->a[i] = amiga.cpu.getA(i); }
    info->samples = (uint32_t)(s->pcm.size() / 2);
    for (size_t i = 0; i < s->pcm.size() && !info->audible; i++) info->audible = s->pcm[i] != 0;
    for (size_t i = 0; i < (size_t)RR_AMIGA_PICTURE_WIDTH * s->rows && !info->nonblack; i++) info->nonblack = (s->picture[i] & 0xFFFFFFu) != 0;
}

extern "C" void rr_amiga_frame_info(const RrAmigaSession *s, RrAmigaFrameInfo *info) {
    Amiga &amiga = *s->amiga;
    const uint64_t basis = 1469598103934665603ull;
    rr_amiga_frame_seen(s, info);
    // The picture the player shows (every row of it is drawn each frame), not vAmiga's whole texture: the texture's
    // blanking lines are not redrawn every frame, so after a quick state is loaded they still hold what the new process
    // drew before (North And South showed it on the first frame after a load), which is no part of the game's picture.
    info->video = rr_wide_digest(basis, s->picture.data(), (size_t)RR_AMIGA_PICTURE_WIDTH * s->rows * sizeof(uint32_t));
    info->pcm = rr_wide_digest(basis, s->pcm.data(), s->pcm.size() * sizeof(int16_t));
    uint64_t ram = rr_wide_digest(basis, amiga.mem.chip, (size_t)amiga.mem.chipRamSize());
    if (amiga.mem.slow) ram = rr_wide_digest(ram, amiga.mem.slow, (size_t)amiga.mem.slowRamSize());
    if (amiga.mem.fast && amiga.mem.fastRamSize()) ram = rr_wide_digest(ram, amiga.mem.fast, (size_t)amiga.mem.fastRamSize());
    info->ram = ram;
}

extern "C" int rr_amiga_set_native(RrAmigaSession *s, int enabled) {
#ifdef RR_AMIGA_NATIVE
    s->native = enabled != 0; update_hook(); return 1;
#else
    (void)s; return !enabled;
#endif
}
extern "C" void rr_amiga_set_observe(RrAmigaSession *s, int enabled) { s->observing = enabled != 0; update_hook(); }
// What the memory holds now, for the conversion's sweep of code (retrorecomp/amiga_codegen.py): each RAM as a big-endian start and size, then its bytes. The conversion's private work
// folder only.
extern "C" int rr_amiga_write_memory(const RrAmigaSession *, const char *path) {
    FILE *o = open_file(path, "wb");
    if (!o) return 0;
    Memory &mem = S->amiga->mem;
    const struct { uint32_t start; size_t size; } regions[] = {
        {0, (size_t)mem.chipRamSize()}, {FAST_BASE, (size_t)mem.fastRamSize()}, {SLOW_BASE, (size_t)mem.slowRamSize()}};
    for (auto &r : regions) {
        if (!r.size) continue;
        std::vector<uint8_t> bytes(r.size);
        for (size_t i = 0; i < r.size; i++) bytes[i] = peek(nullptr, r.start + (uint32_t)i);
        const uint32_t head[2] = {r.start, (uint32_t)r.size};
        for (uint32_t value : head) for (int k = 24; k >= 0; k -= 8) fputc((int)(value >> k & 0xff), o);
        if (fwrite(bytes.data(), 1, bytes.size(), o) != bytes.size()) { fclose(o); return 0; }
    }
    return fclose(o) == 0;
}
extern "C" int rr_amiga_write_observations(const RrAmigaSession *s, const char *path) {
    FILE *o = open_file(path, "wb");
    if (!o) return 0;
    for (auto &e : s->observed) fprintf(o, "%06x %s\n", e.first, e.second.c_str());
    if (fclose(o) != 0) return 0;
    // The Kickstart's beside it, in the same form: this file stays in the private work folder.
    FILE *k = open_file((std::string(path) + ".kick").c_str(), "wb");
    if (!k) return 0;
    for (auto &e : s->kick_observed) fprintf(k, "%06x %s\n", e.first, e.second.c_str());
    return fclose(k) == 0;
}
extern "C" uint64_t rr_amiga_native_count(const RrAmigaSession *) {
#ifdef RR_AMIGA_NATIVE
    return rr_amiga_native_total;
#else
    return 0;
#endif
}
extern "C" uint64_t rr_amiga_translated_count(const RrAmigaSession *) {
#ifdef RR_AMIGA_NATIVE
    return rr_amiga_translated_total;
#else
    return 0;
#endif
}
extern "C" uint64_t rr_amiga_swept_count(const RrAmigaSession *) {
#ifdef RR_AMIGA_NATIVE
    return rr_amiga_swept_total;
#else
    return 0;
#endif
}
extern "C" uint64_t rr_amiga_learned_count(const RrAmigaSession *) {
#ifdef RR_AMIGA_NATIVE
    return rr_amiga_learned_total;
#else
    return 0;
#endif
}
extern "C" uint64_t rr_amiga_walked_count(const RrAmigaSession *) {
#ifdef RR_AMIGA_NATIVE
    return rr_amiga_walked_total;
#else
    return 0;
#endif
}
extern "C" void rr_amiga_set_recorder(RrAmigaSession *s, void (*note)(uint32_t, const uint8_t *, unsigned)) { s->recorder = note; }
extern "C" uint64_t rr_amiga_interpreted_count(const RrAmigaSession *s) { return s->interpreted_count; }
extern "C" void rr_amiga_write_blitter(const RrAmigaSession *s, FILE *o) {
    fprintf(o, "{\"left_midway\":%llu,\"shapes\":[", (unsigned long long)rr_blit_left_midway);
    const char *comma = "";
    for (auto &e : s->blit) {
        fprintf(o, "%s[%u,%u,%d,%llu,%llu,%llu,%llu]", comma, e.first >> 16, e.first & 0xffff, e.second.run != nullptr, (unsigned long long)e.second.native_blits,
                (unsigned long long)e.second.native_words, (unsigned long long)e.second.interpreted_blits, (unsigned long long)e.second.interpreted_words);
        comma = ",";
    }
    fputs("]}", o);
}
extern "C" void rr_amiga_write_display(const RrAmigaSession *s, FILE *o) {
    const auto &agnus = s->amiga->agnus;
    const auto &denise = s->amiga->denise;
    const u64 *disk = s->amiga->paula.diskController.rrCounts;
    fprintf(o, "{\"bitplane_lines\":[%llu,%llu,%llu],\"bitplane_words\":[%llu,%llu],\"line_pass\":[%llu,%llu],\"disk_idle\":[%llu,%llu,%llu,%llu],"
               "\"sprite_slots_left_out\":%llu}",
            (unsigned long long)agnus.rrLines[0], (unsigned long long)agnus.rrLines[1], (unsigned long long)agnus.rrLines[2],
            (unsigned long long)agnus.rrWords[0], (unsigned long long)agnus.rrWords[1],
            (unsigned long long)denise.rrQuietLines[0], (unsigned long long)denise.rrQuietLines[1],
            (unsigned long long)disk[0], (unsigned long long)disk[1], (unsigned long long)disk[2], (unsigned long long)disk[3],
            (unsigned long long)agnus.rrSprSkipped);
}
extern "C" long rr_amiga_resload_calls(const RrAmigaSession *s) { return s->calls; }
extern "C" int rr_amiga_write_resload_log(const RrAmigaSession *s, const char *path) {
    FILE *o = open_file(path, "wb");
    if (!o) return 0;
    fwrite(s->log.data(), 1, s->log.size(), o);
    return fclose(o) == 0;
}

// ---- quick states ----------------------------------------------------------------------------------------------------
// magic, ABI string, the install's identity, frame, inputs held, sizes, a checksum (FNV-1a 64 of the whole file with this field
// zero), then the resload state (its host callbacks are this process's), the keys held, vAmiga's snapshot and the sound path's
// memory. A state of another build or install, or one whose bytes changed, is refused before the machine is touched.
// `port1`: the device port 1 holds (bit 0: the joystick; vAmiga's snapshot does not keep it) and the second joystick's held bits (8-18).
struct StateHead { char magic[16]; char abi[72]; char identity[72]; uint64_t frame; uint32_t joy, mouse_left, mouse_right, snapshot_size, audio_size, port1; uint64_t checksum; };
static constexpr unsigned WAIT_FIELDS = rr_amiga_diskwait::Watch::ALL + 2;
static_assert(sizeof(StateHead) == 200, "the Amiga state header is 200 bytes (retrorecomp/amiga_conversion.py, damaged_states)");

// The rows of the next picture already drawn. A frame ends at the first line of the next one, but only between two instructions: one
// that waits for the bus there (a large blit has it) ends some lines further, and those that are visible are in vAmiga's working
// texture, which no snapshot keeps and a load clears (Toki and Fernandez Must Die, 13 December 2026: the first row of the first
// picture after a load). They are saved with the state, as the picture reads them. 0 rows most of the time.
static int rows_drawn(const RrAmigaSession *s) {
    const auto &pos = s->amiga->agnus.pos;
    const int last = (int)pos.v - (pos.h >= 0x12 ? 1 : 2);       // Agnus::hsyncHandler draws the line before, at cycle $12
    const int rows = last + 1 - (s->ntsc ? FIRST_LINE_NTSC : FIRST_LINE_PAL);
    return rows < 0 ? 0 : rows > s->lines ? s->lines : rows;
}

static uint32_t *working_row(RrAmigaSession *s, int y) {
    Texture &tex = s->amiga->denise.pixelEngine.getWorkingBuffer();
    return (uint32_t *)tex.pixels.ptr + (size_t)((s->ntsc ? FIRST_LINE_NTSC : FIRST_LINE_PAL) + y) * Tex::width + FIRST_TEXEL;
}

// Which field the next picture is (Texture::lof, set when vAmiga starts drawing it): no snapshot keeps it either, and the weave of an
// interlaced screen took the first field after a load for the other one (Hollywood Poker Pro, Uridium 2). In the same word as the rows.
static constexpr uint32_t NEXT_ROWS = 0xFFFFu, NEXT_LOF = 0x10000u;
static uint32_t next_picture(const RrAmigaSession *s) {
    return (uint32_t)rows_drawn(s) | (s->amiga->denise.pixelEngine.getWorkingBuffer().lof ? NEXT_LOF : 0u);
}
static bool next_valid(const RrAmigaSession *s, uint32_t next) { return !(next & ~(NEXT_ROWS | NEXT_LOF)) && (next & NEXT_ROWS) <= (uint32_t)s->lines; }

// The size of what is saved of the next picture: the bitplane pixels of the line being drawn (Denise::dBuffer, empty at a line's start) and
// its borders (Denise::bBuffer), then the rows. vAmiga keeps the buffer's description in a snapshot
// (borderBufferIsDirty, bBufferBplDatBegin, bBufferDiwOpen) but neither buffer, so a state taken in the display area (Shufflepuck Cafe, 66
// lines down) lost the line being drawn, and drew the rest of that picture with the borders of the timeline left.
static constexpr size_t LINE_BYTES = sizeof(Denise::dBuffer), BORDER_BYTES = sizeof(Denise::bBuffer);
static size_t next_bytes(uint32_t next) { return LINE_BYTES + BORDER_BYTES + (size_t)(next & NEXT_ROWS) * RR_AMIGA_PICTURE_WIDTH * sizeof(uint32_t); }

static void rows_save(RrAmigaSession *s, void *out, int rows) {
    uint8_t *p = (uint8_t *)out;
    memcpy(p, s->amiga->denise.dBuffer, LINE_BYTES); p += LINE_BYTES;
    memcpy(p, s->amiga->denise.bBuffer, BORDER_BYTES); p += BORDER_BYTES;         // a session's snapshot: after its saves, aligned on nothing
    for (int y = 0; y < rows; y++) {
        const uint32_t *row = working_row(s, y);
        for (int x = 0; x < RR_AMIGA_PICTURE_WIDTH; x++, p += 4) { const uint32_t pixel = 0xFF000000u | row[2 * x]; memcpy(p, &pixel, 4); }
    }
}

static void rows_load(RrAmigaSession *s, const void *in, uint32_t next) {
    const uint8_t *p = (const uint8_t *)in;
    memcpy(s->amiga->denise.dBuffer, p, LINE_BYTES); p += LINE_BYTES;
    memcpy(s->amiga->denise.bBuffer, p, BORDER_BYTES); p += BORDER_BYTES;
    s->amiga->denise.pixelEngine.getWorkingBuffer().lof = (next & NEXT_LOF) != 0;
    mark_all_undrawn(s, 0);                // the load cleared every texture
    for (int y = 0; y < (int)(next & NEXT_ROWS); y++) {
        uint32_t *row = working_row(s, y);
        for (int x = 0; x < RR_AMIGA_PICTURE_WIDTH; x++, p += 4) { memcpy(&row[2 * x], p, 4); row[2 * x + 1] = row[2 * x]; }
    }
}

// ---- what an image may hold ------------------------------------------------------------------------------------------------
// A quick state comes from a file and a match's image may come from another PC: everything below is checked before the machine, the
// saves or the resload state is touched, and the image is refused whole otherwise. vAmiga's readers take some lengths from the data
// itself; those are the machine's shape, which is this game's own and never changes while it runs.

static uint64_t be64(const uint8_t *p) { uint64_t v = 0; for (int k = 0; k < 8; k++) v = v << 8 | p[k]; return v; }

// The parts of vAmiga's machine that no game of ours uses: the hard drives and their controllers, the diagnostic board, and the six remote
// servers, which nothing starts. Their state is numbers and text their own code believes (a file to open, a transport to call), and it never
// changes here: any image of this game holds them as this process does, in the order of the machine's walk.
static constexpr int IDLE_PARTS = 15;
static void idle_parts(RrAmigaSession *s, CoreComponent *out[IDLE_PARTS]) {
    Amiga &a = *s->amiga;
    auto &m = a.remoteManager;
    CoreComponent *const parts[IDLE_PARTS] = {&a.hd0, &a.hd1, &a.hd2, &a.hd3, &a.hd0con, &a.hd1con, &a.hd2con, &a.hd3con, &a.diagBoard,
                                              &m.rshServer, &m.rpcServer, &m.gdbServer, &m.promServer, &m.serServer, &m.mcpServer};
    std::copy(parts, parts + IDLE_PARTS, out);
}

// Their state, one after the other. A load gives a hard drive without a disk vAmiga's own names (HardDrive::_didLoad): done once here, at the
// start, so the state is the same before and after the first load.
static std::vector<uint8_t> idle_settled(RrAmigaSession *s) {
    CoreComponent *parts[IDLE_PARTS];
    idle_parts(s, parts);
    std::vector<uint8_t> all;
    for (CoreComponent *part : parts) {
        part->_didLoad();
        const size_t before = all.size();
        all.resize(before + (size_t)part->size(false) - 16);
        SerWriter writer(all.data() + before);
        *part << writer;
    }
    return all;
}

// A floppy game's df0, its disk in it: the head where a drive can hold it (vAmiga reads the track there without asking), the disk there,
// and its shape (diameter and density, twice) this disk's own. The rest are times, numbers and the tracks' bytes.
static bool disk_fits(FloppyDrive &drive, const uint8_t *p, size_t expected) {
    static constexpr size_t TRACKS = 168 * 32768, FLAGS = 8;
    std::vector<uint8_t> own(expected);
    SerWriter writer(own.data() + 16);
    static_cast<CoreComponent &>(drive) << writer;       // public there, as idle_settled uses it
    size_t shape = 0;                               // the bytes of the disk's presence and shape, just before its tracks
    { SerCounter counter; auto diameter = drive.disk->getDiameter(); auto density = drive.disk->getDensity();
      counter << diameter << density << diameter << density; shape = (size_t)counter.count + 1; }
    if (expected < 16 + 24 + shape + TRACKS + FLAGS) return false;
    const size_t at = expected - FLAGS - TRACKS - shape;
    return be64(p + 16) <= 83 && be64(p + 24) <= 1 && be64(p + 32) < (uint64_t)drive.disk->bitView(0).size() &&
           !memcmp(p + at, own.data() + at, shape);
}

// The walk of CoreComponent::rrLoad and load(): each component's size (8 bytes), its checksum (8 bytes) and its state. Beside the
// sizes, what a reader follows in the data: the memory's six sizes, a floppy drive's disk (none is ever inserted: the resload layer answers for
// the disks), and the idle parts, which are this process's own byte for byte.
static bool machine_fits(RrAmigaSession *s, const uint8_t *data, size_t size) {
    struct Walk { RrAmigaSession *s; const uint8_t *data; size_t size, at, idle; int part; bool fits; CoreComponent *parts[IDLE_PARTS]; };
    Walk walk{s, data, size, 0, 0, 0, true, {}};
    idle_parts(s, walk.parts);
    Walk *const w = &walk;
    s->amiga->rrPostorder([w](CoreComponent *c) {
        if (!w->fits) return;
        Amiga &amiga = *w->s->amiga;
        const size_t expected = (size_t)c->size(false), left = w->size - w->at;
        const uint8_t *p = w->data + w->at;
        w->fits = left >= expected && be64(p) == expected;
        if (!w->fits) return;
        w->at += expected;
        if (c == &amiga.mem) {
            const auto &config = amiga.mem.getConfig();
            const int64_t sizes[6] = {config.saveRoms ? config.romSize : 0, config.saveRoms ? config.womSize : 0, config.saveRoms ? config.extSize : 0,
                                      config.chipSize, config.slowSize, config.fastSize};
            size_t bytes = sizeof sizes;
            for (int64_t one : sizes) bytes += (size_t)one;
            if (bytes + 16 > expected) { w->fits = false; return; }
            for (int k = 0; k < 6; k++) w->fits = w->fits && be64(p + expected - bytes + 8 * k) == (uint64_t)sizes[k];
        } else if (w->s->floppy && c == &amiga.df0) {
            w->fits = disk_fits(amiga.df0, p, expected);
        } else if (c == &amiga.df0 || c == &amiga.df1 || c == &amiga.df2 || c == &amiga.df3) {
            w->fits = p[expected - 1] == 0;
        } else if (w->part < IDLE_PARTS && c == w->parts[w->part]) {
            const size_t state = expected - 16;
            w->fits = w->s->idle.size() - w->idle >= state && (!state || !memcmp(p + 16, w->s->idle.data() + w->idle, state));
            w->idle += state;
            w->part++;
        }
    });
    return walk.fits && walk.at == size && walk.part == IDLE_PARTS;
}

// A quick state's snapshot file: not compressed (this build never writes it so) and the same walk after its header.
static bool snapshot_fits(RrAmigaSession *s, const uint8_t *data, size_t size) {
    // Two fields read where they are: the header holds a preview picture of half a megabyte, too large for the stack.
    constexpr size_t header = sizeof(SnapshotHeader);
    return size > header && !memcmp(data + offsetof(SnapshotHeader, magic), "VASNAP", 6) &&
           data[offsetof(SnapshotHeader, compressor)] == (u8)Compressor::NONE && machine_fits(s, data + header, size - header);
}

// The sound path's bytes (rrSaveAudio): each sampler's count and its samples, then a part of one size.
static bool audio_fits(RrAmigaSession *s, const uint8_t *audio, size_t size) {
    const auto &port = s->amiga->audioPort;
    size_t rest = port.rrAudioBound(), at = 0;
    for (const auto &sampler : port.sampler) {
        const size_t each = sizeof(i16) + 8;
        int64_t count;
        if (size - at < 8) return false;
        memcpy(&count, audio + at, 8);
        at += 8;
        if (count < 0 || count >= (int64_t)sampler.cap() || (size - at) / each < (size_t)count) return false;
        at += (size_t)count * each;
        rest -= 8 + (size_t)sampler.cap() * each;
    }
    return size - at == rest;
}

template <size_t N> static bool ends(const char (&text)[N]) { return memchr(text, 0, N) != nullptr; }
static bool flags_only(const uint8_t *p, size_t n) { for (size_t i = 0; i < n; i++) if (p[i] > 1) return false; return true; }

// The resload state: what the install fixed at the start is the same, the strings end, the folders being listed are in their slots, and a
// Kickstart that was loaded is the player's own, at the start of this install's ExpMem. The host's callbacks are never taken from an image.
static bool resload_fits(const RrAmigaSession *s, const RrResload &rl) {
    const RrResload &own = s->rl;
    if (rl.slave_base != own.slave_base || rl.slave_version != own.slave_version || rl.slave_flags != own.slave_flags ||
        memcmp(rl.custom, own.custom, sizeof rl.custom) || rl.button_wait != own.button_wait || rl.attn_flags != own.attn_flags ||
        rl.chip_rev != own.chip_rev || rl.eclock != own.eclock || rl.monitor != own.monitor || rl.exp_mem_size != own.exp_mem_size ||
        rl.exp_mem != own.exp_mem || rl.keytrans != own.keytrans || rl.scratch != own.scratch || rl.time_days != own.time_days ||
        rl.time_mins != own.time_mins || rl.time_ticks != own.time_ticks) return false;
    if (!ends(rl.message) || !ends(rl.kick_name) || !ends(rl.kick_wanted_name)) return false;
    for (unsigned i = 0; i < RR_SCAN_SLOTS; i++)
        if (!ends(rl.scans[i].dir) || (rl.scans[i].token && (rl.scans[i].token & 15u) != i)) return false;
    if (rl.kick_loaded > 1) return false;
    return !rl.kick_loaded || ((rl.kick_size == 0x40000 || rl.kick_size == 0x80000) && s->kick.size() == rl.kick_size &&
                               !(rl.exp_mem & (rl.kick_size - 1)) && host_ram(rl.exp_mem, rl.kick_size));
}

// The inputs held: the joysticks' bits (amiga_session.h), and flags.
static bool inputs_fit(uint32_t joy, uint32_t joy2, uint32_t mouse_left, uint32_t mouse_right, uint32_t port1_joystick, const uint8_t keys[128]) {
    return !((joy | joy2) & ~0x7FFu) && mouse_left <= 1 && mouse_right <= 1 && port1_joystick <= 1 && flags_only(keys, 128);
}

// The resload state as an image keeps it: the host's callbacks are addresses of this process, left at zero. memcpy: every byte is the same
// for the same state, the padding too.
static void resload_image(const RrAmigaSession *s, RrResload &out) {
    memcpy(&out, &s->rl, sizeof out);
    memset(&out.host, 0, sizeof out.host);
}

// vAmiga's state and the sound path's, from a quick state (`in_process` false: a Snapshot, checked by vAmiga) or a session's
// snapshot (CoreComponent::rrLoad, every component's size checked before a byte is read). false: refused.
static bool machine_load(RrAmigaSession *s, const uint8_t *data, size_t size, bool in_process, const uint8_t *audio, size_t audio_size) {
    kick_window(false);
    try {
        if (in_process) {
            if (s->amiga->rrLoad(data, (isize)size) != (isize)size) { kick_window(true); return false; }
        } else {
            s->amiga->loadSnapshot(Snapshot(data, (isize)size));
        }
        s->amiga->agnus.rrAfterLoad();   // stage 7's derived state of the timeline left goes
    } catch (std::exception &) {
        kick_window(true);
        return false;
    }
    if (!s->amiga->audioPort.rrLoadAudio(audio, audio_size)) { kick_window(true); return false; }
    s->amiga->audioPort.stream.clear(SamplePair{0, 0});   // the load may have padded the stream; the frames after it hold only what they make
    return true;
}

// The session's own state after machine_load: the resload state (this process's host callbacks kept), the Kickstart's window, the
// frame, the inputs held, port 1's device, the keys, the CPU's speed (the player's own, or the session's), the traps and the hook.
static void after_load(RrAmigaSession *s, RrResload rl, uint64_t frame, unsigned joy, unsigned joy2, int mouse_left, int mouse_right,
                       int port1_joystick, const uint8_t keys[128]) {
    rr_loading_moved(&s->loading);
    rl.host = s->rl.host;
    s->rl = rl;
    // The Kickstart the saved timeline had loaded, wherever it came from (a header loads it before the slave, but
    // resload_LoadKick only when the slave calls it): its copy is in the restored ExpMem, so only the window is set again. A timeline
    // saved before its resload_LoadKick (a session rolled back past it) has none yet: vAmiga's own mapping, as before the call.
    if (s->rl.kick_loaded && s->rl.exp_mem && (s->rl.kick_size == 0x40000 || s->rl.kick_size == 0x80000) && s->kick.size() == s->rl.kick_size) {
        s->kick_base = s->rl.exp_mem;
        s->kick_size = s->rl.kick_size;
    } else if (!s->floppy) {
        s->kick_base = s->kick_size = 0;
    }
    native_kick_window();
    kick_window(true);
    s->frame = frame;
    if (!s->trial) { s->watch.restart(frame, 0); s->press_at = 0; }
    // The inputs held when the state was saved: what the machine's ports hold now.
    s->joy = joy; s->joy2 = joy2; s->mouse_left = mouse_left; s->mouse_right = mouse_right;
    // vAmiga's joysticks come back from a snapshot neutral (a fire button held at the save was lost: a state saved in a Lotus 2 race,
    // fire held, continued with the fire released, 14 Nov 2026), and the next frame's inputs, unchanged, would not press them again: what
    // was held is pressed again here, from neutral, as the frame's inputs would. Port 1 is then plugged as it was saved. vAmiga leaves the
    // second button as the frames taken back held it (Joystick::_didLoad), so it is let go first. Under a « Mouse port » that keeps one
    // device (playing alone: a match follows the device used last) the port is that device's, whatever the state held: the other's buttons
    // are not pressed, since the mode would keep their release away too.
    s->amiga->controlPort2.joystick.trigger(GamePadAction::RELEASE_FIRE2);
    s->amiga->controlPort1.joystick.trigger(GamePadAction::RELEASE_FIRE2);
    joystick_actions(s->amiga->controlPort2.joystick, 0, s->joy);
    if (s->port1_mode != RR_AMIGA_PORT1_MOUSE) joystick_actions(s->amiga->controlPort1.joystick, 0, s->joy2);
    // The mouse's buttons are not neutral after a load: vAmiga keeps them, with the frame of their last change (Sticky: a value shows for
    // two frames at least). A frame run again would read a click of the frames taken back, so they start afresh. In a match they show at
    // once, without the two frames, which no image holds: a seat that rolled back and one that did not read the same button.
    auto &mouse = s->amiga->controlPort1.mouse;
    mouse.leftButton = mouse.rightButton = Sticky<bool>(s->session ? 0 : 2);
    if (s->port1_mode != RR_AMIGA_PORT1_JOYSTICK) {
        if (s->mouse_left) mouse.trigger(GamePadAction::PRESS_LEFT);
        if (s->mouse_right) mouse.trigger(GamePadAction::PRESS_RIGHT);
    }
    s->port1_joystick = s->port1_mode == RR_AMIGA_PORT1_FOLLOW ? port1_joystick : s->port1_mode == RR_AMIGA_PORT1_JOYSTICK;
    s->amiga->controlPort1.setDevice(s->port1_joystick ? ControlPortDevice::JOYSTICK : ControlPortDevice::MOUSE);
    memcpy(s->keys, keys, sizeof s->keys);
    s->amiga->keyboard.rrSetKeysDown(keys);   // the keyboard's own held keys (no snapshot keeps them): those held at the save
    // The snapshot restored the CPU speed it was saved with; the player's own choice holds.
    apply_cpu_factor(s);
    set_traps();
    update_hook();
}

extern "C" int rr_amiga_state_save(RrAmigaSession *s, const char *path, const char *abi, const char *identity) {
    if (s->disk_wait) return 4;            // a disk is being changed: the drive is empty for two seconds
    try {
        // vAmiga saves an ordinary machine: the WOM over ExpMem is lifted around the snapshot (its reader reallocates
        // ROM and WOM buffers by the sizes it was configured with, which an alias is not), then set again. The image and
        // what was patched into it are in slow RAM, which the snapshot keeps. Stage 7's held-back disk events that are due
        // run first: a snapshot keeps none of them (Agnus::rrBeforeSave).
        s->amiga->agnus.rrBeforeSave();
        kick_window(false);
        std::unique_ptr<Snapshot> snap;
        try { snap = s->amiga->takeSnapshot(utl::Compressor::NONE); } catch (...) { kick_window(true); throw; }
        kick_window(true);
        StateHead head{};
        memcpy(head.magic, STATE_MAGIC, sizeof head.magic);
        snprintf(head.abi, sizeof head.abi, "%s", abi ? abi : "");
        snprintf(head.identity, sizeof head.identity, "%s", identity ? identity : "");
        head.frame = s->frame; head.joy = s->joy; head.mouse_left = (uint32_t)s->mouse_left; head.mouse_right = (uint32_t)s->mouse_right;
        head.port1 = (uint32_t)rr_amiga_port1_device(s) | (s->joy2 & 0x7FFu) << 8 | (uint32_t)s->disk_at << 24;
        head.snapshot_size = (uint32_t)snap->data.size;
        // The sound path's own memory (samplers, filters, volume ramps), which the snapshot leaves out.
        std::vector<uint8_t> audio;
        s->amiga->audioPort.rrSaveAudio(audio);
        head.audio_size = (uint32_t)audio.size();
        // The interlaced field held for the picture's weave (amiga_session.h), after the sound: 0, or 1 | its long-frame bit << 1, then its lines.
        const uint32_t held_info = s->held_lof >= 0 && s->held.size() == (size_t)RR_AMIGA_PICTURE_WIDTH * s->lines ? 1u | (uint32_t)s->held_lof << 1 : 0u;
        const size_t held_bytes = held_info ? s->held.size() * sizeof(uint32_t) : 0;
        // Then the field before it, the same way (kept only when it is the frame just before the held one).
        const uint32_t prior_info = held_info && s->prior_lof >= 0 && s->prior_frame + 1 == s->held_frame && s->prior.size() == s->held.size()
                                    ? 1u | (uint32_t)s->prior_lof << 1 : 0u;
        const size_t prior_bytes = prior_info ? s->prior.size() * sizeof(uint32_t) : 0;
        // Then the next picture: its field and the number of its rows already drawn, then their pixels.
        const uint32_t next_rows = next_picture(s);
        std::vector<uint8_t> next(next_bytes(next_rows));
        rows_save(s, next.data(), (int)(next_rows & NEXT_ROWS));
        RrResload rl;
        resload_image(s, rl);
        uint64_t sum = fnv(14695981039346656037ull, &head, sizeof head);
        sum = fnv(sum, &rl, sizeof rl);
        sum = fnv(sum, s->keys, sizeof s->keys);
        sum = fnv(sum, snap->data.ptr, (size_t)snap->data.size);
        sum = fnv(sum, audio.data(), audio.size());
        sum = fnv(sum, &held_info, sizeof held_info);
        sum = fnv(sum, s->held.data(), held_bytes);
        sum = fnv(sum, &prior_info, sizeof prior_info);
        sum = fnv(sum, s->prior.data(), prior_bytes);
        sum = fnv(sum, &next_rows, sizeof next_rows);
        sum = fnv(sum, next.data(), next.size());
        int64_t waits[WAIT_FIELDS] = {};       // a game of several disks: its watch, the next trial, a press to come
        const size_t waits_bytes = s->disks.size() > 1 ? sizeof waits : 0;
        s->watch.save(waits, s->disk_cues);
        waits[WAIT_FIELDS - 2] = (int64_t)s->try_next; waits[WAIT_FIELDS - 1] = (int64_t)s->press_at;
        head.checksum = fnv(sum, waits, waits_bytes);
        std::string temporary = std::string(path) + ".tmp";
        FILE *f = open_file(temporary.c_str(), "wb");
        if (!f) return 4;
        bool ok = fwrite(&head, sizeof head, 1, f) == 1 && fwrite(&rl, sizeof rl, 1, f) == 1 &&
                  fwrite(s->keys, sizeof s->keys, 1, f) == 1 && fwrite(snap->data.ptr, 1, (size_t)snap->data.size, f) == (size_t)snap->data.size &&
                  fwrite(audio.data(), 1, audio.size(), f) == audio.size() && fwrite(&held_info, sizeof held_info, 1, f) == 1 &&
                  fwrite(s->held.data(), 1, held_bytes, f) == held_bytes && fwrite(&prior_info, sizeof prior_info, 1, f) == 1 &&
                  fwrite(s->prior.data(), 1, prior_bytes, f) == prior_bytes && fwrite(&next_rows, sizeof next_rows, 1, f) == 1 &&
                  fwrite(next.data(), 1, next.size(), f) == next.size() && fwrite(waits, 1, waits_bytes, f) == waits_bytes;
        ok = fclose(f) == 0 && ok;
        std::error_code ec;
        if (ok) fs::rename(upath(temporary), upath(path), ec);
        if (!ok || ec) { fs::remove(upath(temporary), ec); return 4; }
        return 0;
    } catch (std::exception &) {
        return 4;
    }
}

extern "C" int rr_amiga_state_load(RrAmigaSession *s, const char *path, const char *abi, const char *identity) {
    finish_swap(s);                        // the checks below read the shape of the disk in the drive
    FILE *f = open_file(path, "rb");
    if (!f) return 1;
    StateHead head{};
    RrResload rl{};
    uint8_t keys[128];
    std::vector<uint8_t> data;
    bool ok = fread(&head, sizeof head, 1, f) == 1;
    if (ok && (memcmp(head.magic, STATE_MAGIC, sizeof head.magic) || strncmp(head.abi, abi ? abi : "", sizeof head.abi) ||
               strncmp(head.identity, identity ? identity : "", sizeof head.identity))) { fclose(f); return 2; }
    ok = ok && !(head.port1 & ~0xF07FF01u);    // only the device bit, the joystick's bits and the disk in the drive
    const size_t disk = head.port1 >> 24;
    ok = ok && (disk < s->disks.size() || !disk);
    ok = ok && fread(&rl, sizeof rl, 1, f) == 1 && fread(keys, sizeof keys, 1, f) == 1 && head.snapshot_size && head.snapshot_size < (256u << 20) && head.audio_size < (64u << 20);
    std::vector<uint8_t> audio;
    if (ok) { data.resize(head.snapshot_size); ok = fread(data.data(), 1, data.size(), f) == data.size(); }
    if (ok) { audio.resize(head.audio_size); ok = fread(audio.data(), 1, audio.size(), f) == audio.size(); }
    uint32_t held_info = 0;
    std::vector<uint32_t> held;
    ok = ok && fread(&held_info, sizeof held_info, 1, f) == 1 && !(held_info & ~3u) && (held_info & 1u || !held_info);
    if (ok && held_info) { held.resize((size_t)RR_AMIGA_PICTURE_WIDTH * s->lines); ok = fread(held.data(), sizeof(uint32_t), held.size(), f) == held.size(); }
    uint32_t prior_info = 0;
    std::vector<uint32_t> prior;
    ok = ok && fread(&prior_info, sizeof prior_info, 1, f) == 1 && !(prior_info & ~3u) && (prior_info & 1u || !prior_info) && (held_info || !prior_info);
    if (ok && prior_info) { prior.resize((size_t)RR_AMIGA_PICTURE_WIDTH * s->lines); ok = fread(prior.data(), sizeof(uint32_t), prior.size(), f) == prior.size(); }
    uint32_t next_rows = 0;
    std::vector<uint8_t> next;
    ok = ok && fread(&next_rows, sizeof next_rows, 1, f) == 1 && next_valid(s, next_rows);
    if (ok) { next.resize(next_bytes(next_rows)); ok = fread(next.data(), 1, next.size(), f) == next.size(); }
    int64_t waits[WAIT_FIELDS] = {};
    const size_t waits_bytes = s->disks.size() > 1 ? sizeof waits : 0;
    ok = ok && fread(waits, 1, waits_bytes, f) == waits_bytes;
    uint8_t extra;
    ok = ok && fread(&extra, 1, 1, f) == 0;      // nothing after the fields
    fclose(f);
    if (ok) {
        const uint64_t expected = head.checksum;
        head.checksum = 0;
        uint64_t sum = fnv(14695981039346656037ull, &head, sizeof head);
        sum = fnv(sum, &rl, sizeof rl);
        sum = fnv(sum, keys, sizeof keys);
        sum = fnv(sum, data.data(), data.size());
        sum = fnv(sum, audio.data(), audio.size());
        sum = fnv(sum, &held_info, sizeof held_info);
        sum = fnv(sum, held.data(), held.size() * sizeof(uint32_t));
        sum = fnv(sum, &prior_info, sizeof prior_info);
        sum = fnv(sum, prior.data(), prior.size() * sizeof(uint32_t));
        sum = fnv(sum, &next_rows, sizeof next_rows);
        sum = fnv(sum, next.data(), next.size());
        ok = fnv(sum, waits, waits_bytes) == expected;
    }
    // A checksum says the bytes are the ones written, not who wrote them.
    ok = ok && inputs_fit(head.joy, head.port1 >> 8 & 0x7FFu, head.mouse_left, head.mouse_right, head.port1 & 1u, keys) && resload_fits(s, rl) &&
         audio_fits(s, audio.data(), audio.size()) && snapshot_fits(s, data.data(), data.size());
    rr_amiga_diskwait::Watch watch;
    auto cues = s->disk_cues;
    ok = ok && (!waits_bytes || (watch.load(waits, head.frame, cues) && waits[WAIT_FIELDS - 2] >= 0 && waits[WAIT_FIELDS - 2] < (int64_t)(2 * s->disks.size()) &&
                                 waits[WAIT_FIELDS - 1] >= 0 && waits[WAIT_FIELDS - 1] <= (int64_t)(head.frame + FIRE_AFTER)));
    if (!ok) return 3;
    leave_disk(s);
    if (!machine_load(s, data.data(), data.size(), false, audio.data(), audio.size())) return 3;
    after_load(s, rl, head.frame, head.joy, head.port1 >> 8 & 0x7FFu, (int)head.mouse_left, (int)head.mouse_right, (int)(head.port1 & 1u), keys);
    s->disk_at = disk;
    // The field the saved frame ended with, for the next frame's weave (none held: the next interlaced frame starts alone).
    s->held = std::move(held);
    s->held_lof = held_info ? (int)(held_info >> 1 & 1u) : -1;
    s->held_frame = head.frame;
    s->prior = std::move(prior);
    s->prior_lof = prior_info ? (int)(prior_info >> 1 & 1u) : -1;
    s->prior_frame = head.frame - 1;
    rows_load(s, next.data(), next_rows);
    if (waits_bytes) { s->watch = watch; s->disk_cues = std::move(cues); s->try_next = (size_t)waits[WAIT_FIELDS - 2]; s->press_at = (uint64_t)waits[WAIT_FIELDS - 1]; }
    return 0;
}

// ---- the in-process snapshot of a multiplayer session (rollback) ----------------------------------------------------------
// The head (named fields), the resload state as this process holds it (its host callbacks are this process's: never sent), vAmiga's
// state (CoreComponent::rrSave: the same bytes as a quick state's snapshot, without its checksums), the sound path, a session's saves.
struct SnapHead { uint32_t magic, vamiga, audio, overlay, rows, disk; uint64_t frame; uint32_t joy, joy2, mouse_left, mouse_right, port1_joystick; uint8_t keys[128], keys_down[128]; };
static constexpr uint32_t SNAP_MAGIC = 0x52524153u;   // "RRAS"

extern "C" size_t rr_amiga_snap_bound(RrAmigaSession *s) {
    kick_window(false);
    const size_t machine = (size_t)s->amiga->size();
    kick_window(true);
    return sizeof(SnapHead) + sizeof(RrResload) + machine + s->amiga->audioPort.rrAudioBound() + s->overlay.size() +
           next_bytes((uint32_t)s->lines);
}

extern "C" size_t rr_amiga_snap_save(RrAmigaSession *s, void *buffer, size_t capacity) {
    uint8_t *out = (uint8_t *)buffer;
    SnapHead head{};
    size_t at = sizeof head + sizeof s->rl;
    if (capacity < at || s->disk_wait) return 0;
    try {
        s->amiga->agnus.rrBeforeSave();     // as a quick state: no disk event or batched line is left held back
        kick_window(false);
        isize n = 0;
        try { n = s->amiga->rrSave(out + at, (isize)(capacity - at)); } catch (...) { kick_window(true); throw; }
        kick_window(true);
        if (n <= 0) return 0;
        head.vamiga = (uint32_t)n;
        at += (size_t)n;
    } catch (std::exception &) {
        return 0;
    }
    const size_t audio = s->amiga->audioPort.rrSaveAudioTo(out + at, capacity - at);
    if (!audio) return 0;
    head.audio = (uint32_t)audio;
    at += audio;
    if (s->overlay_used > capacity - at) return 0;
    memcpy(out + at, s->overlay.data(), s->overlay_used);
    head.overlay = (uint32_t)s->overlay_used;
    at += s->overlay_used;
    // The rows of the next picture already drawn, as a quick state.
    head.rows = next_picture(s);
    const size_t rows = next_bytes(head.rows);
    if (rows > capacity - at) return 0;
    rows_save(s, out + at, (int)(head.rows & NEXT_ROWS));
    at += rows;
    head.magic = SNAP_MAGIC;
    head.frame = s->frame; head.joy = s->joy; head.joy2 = s->joy2; head.disk = (uint32_t)s->disk_at;
    head.mouse_left = (uint32_t)s->mouse_left; head.mouse_right = (uint32_t)s->mouse_right; head.port1_joystick = (uint32_t)s->port1_joystick;
    memcpy(head.keys, s->keys, sizeof head.keys);
    s->amiga->keyboard.rrKeysDown(head.keys_down);
    memcpy(out, &head, sizeof head);
    RrResload rl;
    resload_image(s, rl);
    memcpy(out + sizeof head, &rl, sizeof rl);
    return at;
}

extern "C" int rr_amiga_snap_load(RrAmigaSession *s, const void *buffer, size_t size) {
    const uint8_t *in = (const uint8_t *)buffer;
    finish_swap(s);
    SnapHead head;
    RrResload rl;
    if (!buffer || size < sizeof head + sizeof rl) return 0;
    memcpy(&head, in, sizeof head);
    memcpy(&rl, in + sizeof head, sizeof rl);
    if (head.magic != SNAP_MAGIC || (head.disk && head.disk >= s->disks.size()) || !next_valid(s, head.rows) ||
        (uint64_t)sizeof head + sizeof rl + head.vamiga + head.audio + head.overlay + next_bytes(head.rows) != size) return 0;
    // The parts are inside the image; each is checked before the first one is loaded, so a refused image changes nothing.
    const uint8_t *machine = in + sizeof head + sizeof rl, *audio = machine + head.vamiga, *saves = audio + head.audio, *rows = saves + head.overlay;
    if (!inputs_fit(head.joy, head.joy2, head.mouse_left, head.mouse_right, head.port1_joystick, head.keys) || !flags_only(head.keys_down, 128) ||
        !resload_fits(s, rl) || !overlay_valid(saves, head.overlay, s->overlay.size()) || !audio_fits(s, audio, head.audio) ||
        !machine_fits(s, machine, head.vamiga)) return 0;
    leave_disk(s);
    if (!machine_load(s, machine, head.vamiga, true, audio, head.audio)) return 0;
    s->disk_at = head.disk;
    memcpy(s->overlay.data(), saves, head.overlay);
    s->overlay_used = head.overlay;
    rows_load(s, rows, head.rows);
    after_load(s, rl, head.frame, head.joy, head.joy2, (int)head.mouse_left, (int)head.mouse_right, (int)head.port1_joystick, head.keys);
    s->amiga->keyboard.rrSetKeysDown(head.keys_down);   // exactly the keyboard's (a full queue may not have taken a held key)
    // The picture's held fields belong to the timeline left (no allocation: the buffers keep their room).
    s->held.clear(); s->held_lof = -1;
    s->prior.clear(); s->prior_lof = -1;
    s->pcm.clear();
    return 1;
}

// ---- the disk a game waits for, put in without the player --------------------------------------------------------------------
// A wait is proved before the drive is touched: the machine is kept, the frames to come are run with another disk (and a fire press, for a
// game that waits for one), and taken back. The disk is the right one when the game goes on to read many more cylinders with it than with
// the disk already there. A game may write on its disk as soon as it has it (a score table): a few sectors, written in place, are taken only
// if it then loads from that disk and from no other one of the set. Only then does it go in, for good, through the same calls: what follows is what the
// trial saw. Everything counts in frames of the machine, so the reference and the converted game change the same disk at the same frame.
// Frames of a trial: without any reading (an AmigaDOS that idles looks at once), for a disk hardly read, for one the game began to read.
static constexpr int TRIAL_NONE = 500, TRIAL_CALM = 300, TRIAL_FRAMES = 700, TRIAL_LONG = 1500;
static constexpr int TRIAL_QUIET = 300, TRIAL_LEFT = 150;       // frames since the last reading that end it: of a disk being read, of one hardly read
static constexpr size_t TRIAL_LOADS = 8, TRIAL_BEGUN = 3;     // cylinders read: a trial ends early; the least for a right disk

static constexpr int TRIAL_WRITES = 11;                       // sectors a game may change on a disk it is tried with: a track's worth

// What the game does with a disk: the cylinders it reads (-1 when it stopped, or wrote more than TRIAL_WRITES), the frames run, those since its
// last reading, and whether it wrote.
struct Trial { int cylinders = -1, frames = 0, quiet = 0; bool wrote = false; };

// Every count the report makes of what ran. A trial's frames are taken back, so what they counted is too.
struct Counts {
    uint64_t interpreted, kick_interpreted, left_midway, lines[3], words[2], quiet_lines[2], idle[4], sprites;
    long calls;
    decltype(RrAmigaSession::blit) blit;
#ifdef RR_AMIGA_NATIVE
    uint64_t native[6];
#endif
};
template <class Move> static void each_count(RrAmigaSession *s, Counts &c, Move move) {
    auto &agnus = s->amiga->agnus;
    move(s->interpreted_count, c.interpreted); move(s->kick_interpreted, c.kick_interpreted); move(s->calls, c.calls);
    move(s->blit, c.blit); move(rr_blit_left_midway, c.left_midway); move(agnus.rrSprSkipped, c.sprites);
    for (int n = 0; n < 3; n++) move(agnus.rrLines[n], c.lines[n]);
    for (int n = 0; n < 2; n++) { move(agnus.rrWords[n], c.words[n]); move(s->amiga->denise.rrQuietLines[n], c.quiet_lines[n]); }
    for (int n = 0; n < 4; n++) move(s->amiga->paula.diskController.rrCounts[n], c.idle[n]);
#ifdef RR_AMIGA_NATIVE
    uint64_t *const native[6] = {&rr_amiga_native_total, &rr_amiga_translated_total, &rr_amiga_swept_total, &rr_amiga_learned_total, &rr_amiga_walked_total,
                                 &rr_amiga_kick_total};
    for (int n = 0; n < 6; n++) move(*native[n], c.native[n]);
#endif
}

// The game run for `frames` frames with the disk `index` in the drive (0: as long as it tells something). The session is as before afterwards.
// `calm`: AmigaDOS idles, and looks at a disk as soon as it is in the drive.
static Trial disk_trial(RrAmigaSession *s, size_t index, bool fire, int frames, bool calm = false) {
    static std::vector<uint8_t> image;                      // kept: a trial allocates it once
    image.resize(rr_amiga_snap_bound(s));
    const size_t size = rr_amiga_snap_save(s, image.data(), image.size());
    if (!size) return {};
    struct Shown { std::vector<int16_t> pcm; std::vector<uint32_t> picture, held, prior; int rows, held_lof, prior_lof; uint64_t held_frame, prior_frame; bool seen; int view[4]; };
    Shown shown{s->pcm, s->picture, s->held, s->prior, s->rows, s->held_lof, s->prior_lof, s->held_frame, s->prior_frame, s->view_seen, {}};
    std::copy(s->view, s->view + 4, shown.view);
    std::vector<rr_amiga_disksave::Tracks> written;
    for (const auto &disk : s->disks) written.push_back(disk.changed);
    const bool saves = s->saves, effects = s->effects, modified = s->amiga->df0.disk && s->amiga->df0.disk->isModified();
    const uint64_t dirty = s->disk_dirty, press = s->press_at;
    Counts counts{};
    each_count(s, counts, [](auto &live, auto &kept) { kept = live; });
    s->trial = true; s->saves = false; s->effects = false;
    s->amiga->denise.frameSkips = 1 << 20;                  // no line is drawn: vAmiga's own warp mode, several times faster

    const uint64_t start = s->frame;
    const size_t home = s->disk_at;
    std::set<int> cylinders;
    bool sound = true;
    if (index != s->disk_at) {
        leave_disk(s);
        s->amiga->agnus.rrBeforeSave();
        s->amiga->df0.ejectDisk(0);
        s->disk_dirty = 0; s->disk_at = index; s->disk_wait = SWAP_FRAMES;
    }
    const rr_amiga_disksave::Tracks before = s->disks[index].changed;
    s->press_at = fire ? start + FIRE_AFTER : 0;
    if (fire) {                                             // what the player holds now is let go before the press
        static const uint8_t none[128] = {};
        rr_amiga_joystick(s, 0);
        if (s->joy2) rr_amiga_joystick2(s, 0);
        if (s->mouse_left || s->mouse_right) rr_amiga_mouse(s, 0, 0, 0, 0);
        rr_amiga_keys(s, none);
    }
    uint64_t last = start;
    const auto on = [&] {
        const uint64_t ran = s->frame - start;
        if (s->amiga->df0.isWriting() && ran < (uint64_t)TRIAL_LONG) return true;      // a track is judged once it is whole
        if (frames) return ran < (uint64_t)frames;
        if (cylinders.empty()) return ran < (uint64_t)(calm ? TRIAL_CALM : TRIAL_NONE);
        if (cylinders.size() < TRIAL_BEGUN) return ran < (uint64_t)TRIAL_FRAMES && s->frame - last < (uint64_t)TRIAL_LEFT;
        return cylinders.size() < TRIAL_LOADS && ran < (uint64_t)TRIAL_LONG && s->frame - last < (uint64_t)TRIAL_QUIET;
    };
    while (sound && on()) {
        sound = rr_amiga_frame(s) == 0;
        if (s->alive && !((s->frame - start) % 25)) s->alive();
        if (sound && disk_read_now(s)) { cylinders.insert((int)s->amiga->df0.currentCyl()); last = s->frame; }
    }
    Trial result;
    result.frames = (int)(s->frame - start);
    result.quiet = (int)(s->frame - last);
    if (sound && !s->disk_wait && index != home) {
        const auto after = changed_tracks(s, index);
        result.wrote = after != before;
        const int sectors = result.wrote ? rr_amiga_disksave::sectors_written(s->disks[index].original, before, after) : 0;
        if (sectors < 0 || sectors > TRIAL_WRITES) sound = false;
    }

    s->error.clear(); s->quit = false;
    const bool back = rr_amiga_snap_load(s, image.data(), size) != 0;
    s->amiga->denise.frameSkips = 0;
    each_count(s, counts, [](auto &live, auto &kept) { live = std::move(kept); });
    s->trial = false; s->saves = saves; s->effects = effects; s->disk_dirty = dirty; s->press_at = press;
    for (size_t n = 0; n < s->disks.size(); n++) s->disks[n].changed = std::move(written[n]);
    if (s->amiga->df0.disk) s->amiga->df0.disk->setModified(modified);
    s->pcm = std::move(shown.pcm); s->picture = std::move(shown.picture); s->held = std::move(shown.held); s->prior = std::move(shown.prior);
    s->rows = shown.rows; s->held_lof = shown.held_lof; s->prior_lof = shown.prior_lof; s->held_frame = shown.held_frame; s->prior_frame = shown.prior_frame;
    s->view_seen = shown.seen; std::copy(shown.view, shown.view + 4, s->view);
    if (!back) { s->error = "The machine could not be put back after a disk was tried."; return {}; }
    if (sound) result.cylinders = (int)cylinders.size();
    return result;
}

static void disk_auto(RrAmigaSession *s) {
    if (s->disk_wait || s->press_at || !s->amiga->df0.disk) return;
    const FloppyDrive &drive = s->amiga->df0;
    unsigned cue = 0;
    const bool idles = !drive.getMotor() && in_kickstart(s->amiga->cpu.getPC() & 0xFFFFFFu);
    const uint64_t picture = s->cue_pictures || (idles && s->watch.loaded) ? picture_digest(s) : 0;
    auto wait = s->watch.note(s->frame, disk_read_now(s), (int)drive.currentCyl() * 2 + (int)drive.currentHead(), drive.getMotor(),
                                    s->amiga->cpu.getPC(), picture, s->disk_cues, cue);
    int asked = -1;
    if (s->watch.look(s->frame, idles)) {
        const Memory &mem = s->amiga->mem;
        for (size_t n = 0; n < s->volumes.size() && asked < 0; n++) {
            if (n == s->disk_at || s->volumes[n].empty()) continue;
            int64_t places = rr_amiga_diskwait::asked(mem.chip, (size_t)mem.chipRamSize(), s->volumes[n]);
            if (mem.slow) places ^= rr_amiga_diskwait::asked(mem.slow, (size_t)mem.slowRamSize(), s->volumes[n]) >> 1;
            if (s->watch.worth(n, places)) asked = (int)n;
        }
        if (asked >= 0) wait = rr_amiga_diskwait::ASKED;
    }
    if (s->watch.calm(s->frame, idles ? picture : 0) && idles && wait == rr_amiga_diskwait::NONE) wait = rr_amiga_diskwait::CALM;
    if (wait == rr_amiga_diskwait::NONE || drive.isWriting() || drive.disk->isModified()) return;
    // One trial at a time, in turn: each other disk, alone and with a fire press; a request seen by the conversion starts with its own answer.
    const size_t others = s->disks.size() - 1;
    size_t index;
    bool fire, known = false;
    if (wait == rr_amiga_diskwait::ASKED) {              // by its name: that disk, and no fire (a requester closes by itself)
        index = (size_t)asked; fire = false; known = true;
    } else if (wait == rr_amiga_diskwait::CALM) {
        index = (s->disk_at + 1 + s->watch.turn) % s->disks.size(); fire = false;
    } else if (wait == rr_amiga_diskwait::CUED && !s->watch.tried && s->disk_cues[cue].disk != s->disk_at) {
        index = s->disk_cues[cue].disk; fire = s->disk_cues[cue].press; known = true;
    } else {
        index = (s->disk_at + 1 + s->try_next / 2) % s->disks.size(); fire = s->try_next % 2 != 0;
        s->try_next = (s->try_next + 1) % (2 * others);
    }
    // The disk of a request the conversion saw and proved needs no comparison. Else, right: the game reads much more than it does with the disk already there, or it stops polling while it goes on with that one.
    const Trial with = disk_trial(s, index, fire, 0, wait == rr_amiga_diskwait::CALM);
    // Without it: the frames the drive had with it, the two seconds it stood empty apart. A disk that is not clearly right gets them all.
    const int rest = with.cylinders >= (int)TRIAL_LOADS ? with.frames - SWAP_FRAMES : with.frames;
    bool right = false;
    if (known && with.cylinders >= (int)TRIAL_LOADS) right = true;
    else if (wait == rr_amiga_diskwait::CALM) right = with.cylinders >= (int)TRIAL_LOADS && disk_trial(s, s->disk_at, false, rest).cylinders < (int)TRIAL_BEGUN;
    else if (wait == rr_amiga_diskwait::ASKED) right = with.cylinders >= (int)TRIAL_BEGUN && with.cylinders > disk_trial(s, s->disk_at, false, rest).cylinders;
    else if (with.cylinders >= (int)TRIAL_BEGUN) {
        const Trial without = disk_trial(s, s->disk_at, fire, rest);
        right = with.cylinders >= (int)TRIAL_LOADS ? without.cylinders * 2 <= with.cylinders
                                                   : with.quiet >= TRIAL_QUIET && without.cylinders < with.cylinders && without.quiet < without.frames - SWAP_FRAMES;
    }
    // It wrote on it: the right disk is the only one the game loads from, whatever told of the request.
    if (right && with.wrote) {
        right = with.cylinders >= (int)TRIAL_LOADS;
        for (size_t n = 0; right && n < s->disks.size(); n++)
            if (n != index) right = disk_trial(s, n, fire, n == s->disk_at ? rest : with.frames).cylinders * 2 <= with.cylinders;
    }
    if (!s->error.empty()) return;
    if (!right && wait == rr_amiga_diskwait::ASKED) { s->auto_refused[0]++; s->watch.unasked(s->frame, index); return; }
    if (!right && wait == rr_amiga_diskwait::CALM) { s->auto_refused[0]++; s->watch.unmoved(s->frame, (unsigned)others); return; }
    if (!right) { s->auto_refused[wait == rr_amiga_diskwait::CUED]++; s->watch.refused(s->frame, (unsigned)(2 * others)); return; }
    if (rr_amiga_insert_disk(s, (unsigned)index)) return;
    s->try_next = 0;
    s->auto_changes.push_back({s->frame, (unsigned)index, fire});
    if (fire) s->press_at = s->frame + FIRE_AFTER;
}

static void put_le(uint64_t &h, uint64_t value, int bytes) {
    for (int b = 0; b < bytes; b++) { const uint8_t v = (uint8_t)(value >> (8 * b)); h = fnv(h, &v, 1); }
}

extern "C" uint64_t rr_amiga_digest(RrAmigaSession *s) {
    // vAmiga's state through the snapshot's own walk, into a buffer kept for the digests (the first one sizes it).
    static std::vector<uint8_t> scratch;
    uint64_t h = 14695981039346656037ull;
    put_le(h, s->frame, 8);
    put_le(h, s->joy, 4); put_le(h, s->joy2, 4); put_le(h, (uint32_t)s->mouse_left, 4); put_le(h, (uint32_t)s->mouse_right, 4);
    put_le(h, (uint32_t)s->port1_joystick, 4);
    put_le(h, s->kick_base, 4); put_le(h, s->kick_size, 4);
    put_le(h, s->rl.io_error, 4); put_le(h, s->rl.kick_loaded, 1);
    h = fnv(h, s->keys, sizeof s->keys);
    {
        uint8_t down[128];
        s->amiga->keyboard.rrKeysDown(down);
        h = fnv(h, down, sizeof down);
    }
    try {
        kick_window(false);
        const size_t need = (size_t)s->amiga->size();
        if (scratch.size() < need) scratch.resize(need);
        isize n = 0;
        try { s->amiga->agnus.rrBeforeSave(); n = s->amiga->rrSave(scratch.data(), (isize)scratch.size()); } catch (...) { kick_window(true); throw; }
        kick_window(true);
        put_le(h, (uint64_t)n, 8);
        h = rr_wide_digest(h, scratch.data(), (size_t)std::max<isize>(n, 0));
    } catch (std::exception &) {
        put_le(h, 0, 8);
    }
    put_le(h, s->overlay_used, 8);
    return fnv(h, s->overlay.data(), s->overlay_used);
}

extern "C" void rr_amiga_side_effects(RrAmigaSession *s, int allowed) { s->effects = allowed != 0; }

// The session's saves as one image: "RRSV", then the overlay's entries (amiga_session.cpp, overlay_walk). Never empty, so a host
// without saves still sends one, and a guest then plays without its own.
static constexpr uint8_t SAVES_MAGIC[4] = {'R', 'R', 'S', 'V'};

extern "C" size_t rr_amiga_session_save(RrAmigaSession *s, void *out, size_t capacity) {
    const size_t need = sizeof SAVES_MAGIC + s->overlay_used;
    if (!s->session) return 0;
    if (!out) return need;
    if (capacity < need) return 0;
    memcpy(out, SAVES_MAGIC, sizeof SAVES_MAGIC);
    memcpy((uint8_t *)out + sizeof SAVES_MAGIC, s->overlay.data(), s->overlay_used);
    return need;
}

// The host's saves written back at the match's clean end: the overlay's last entry of every name, to the save folder, the previous
// files kept in "<save folder>.bak" (amiga_savefile.h, commit_folder). The overlay stays as it is.
extern "C" int rr_amiga_session_save_commit(RrAmigaSession *s) {
    if (!s->session || s->save_dir.empty() || s->folder_gone) return 0;
    std::map<std::string, std::optional<std::vector<uint8_t>>> last;
    overlay_walk(s->overlay.data(), s->overlay_used, [&](const std::string &name, bool removed, const uint8_t *bytes, uint32_t n) {
        if (removed) last[name] = std::nullopt;
        else last[name] = std::vector<uint8_t>(bytes, bytes + n);
    });
    fs::path backup = s->save_dir;
    backup += ".bak";
    size_t held = 0;                                       // a file held at the start: the match began without it, so its save is not this one
    for (const std::string &name : s->held_files) held += last.erase(name);
    return rr_amiga_savefile::commit_folder(s->save_dir, backup, last) && !held ? 1 : 0;
}

extern "C" int rr_amiga_session_save_put(RrAmigaSession *s, const void *in, size_t size) {
    const uint8_t *p = (const uint8_t *)in;
    if (!s->session || !in || size < sizeof SAVES_MAGIC || memcmp(p, SAVES_MAGIC, sizeof SAVES_MAGIC)) return 0;
    p += sizeof SAVES_MAGIC;
    size -= sizeof SAVES_MAGIC;
    if (!overlay_valid(p, size, s->overlay.size())) return 0;
    memcpy(s->overlay.data(), p, size);
    s->overlay_used = size;
    return 1;
}
