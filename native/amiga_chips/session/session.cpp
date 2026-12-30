// A WHDLoad install on our machine (MIT, ours): RR's session interface (native/amiga_machine/amiga_session.h) without vAmiga. RR's player and
// its resload layer are used as they are; this file takes the place of amiga_session.cpp, whose memory layout and start it follows, so
// that both can be compared frame by frame. An Amiga 500, or an Amiga 500 Plus or 600 with the ECS Denise, without a Kickstart, or an Amiga 1200, at
// 50 or 60 Hz; on the first two also a game on its floppy disks with a Kickstart (floppy.h). What it does not have yet is refused with its reason.
#include "session.h"
#ifdef RR_AMIGA_LINKED
#include "amiga_payload.h"
#endif

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <type_traits>

namespace fs = std::filesystem;
using namespace vamiga;
namespace vamiga::moira { extern bool (*rr_moira_native)(Moira &, u32 pc, u16 opcode); extern u32 rr_moira_trap_base, rr_moira_trap_size; }

static constexpr uint32_t SLOW_BASE = 0xC00000, SLOW_SIZE = 0x180000, FAST_BASE = 0x200000, FAST_MAX = 0x800000;
static constexpr uint32_t ROM_SIZE = 0x80000;
static uint32_t slow_slave_area(uint32_t exp_size) { return (SLOW_BASE + exp_size + 0xFFF) & ~0xFFFu; }
// The Amiga 1200's ExpMem is always in fast RAM (RR's session has the reason).
static bool exp_in_fast(uint32_t exp_size, bool a1200) { return exp_size && (a1200 || slow_slave_area(exp_size) + 0x7FFF0 >= SLOW_BASE + SLOW_SIZE); }
// The picture shown, in the machine's, which has rr_machine_picture_width pixels a line: from which line, and which high resolution pixel.
static constexpr int LINES = 313, FIRST_LINE = 32, FIRST_LINE_NTSC = 26, FIRST_PIXEL = 226, FIRST_PIXEL_WIDE = 154;
static constexpr uint16_t UNDRAWN = 0xFFFF; // no pixel of the machine's: they have twelve bits, and the last one for half brightness
static constexpr uint32_t UNDRAWN_WIDE = 0xFFFFFFFF; // nor of the Amiga 1200's, which have twenty-four
static constexpr uint32_t BOOT_CLOCKS = 227, BOOT_CLOCKS_1200 = 0x20, BOOT_TICK = 4, SAMPLES = 2048;
static constexpr int START_CYCLES_1200 = 9, START_CYCLES_1200_NTSC = 6; // observed, 5 to 8 give the same frames at 60 Hz
static constexpr int NTSC_START = 4; // on the Amiga 500 RR's boot program ends this many clocks further into the frame at 60 Hz: observed, 2 to 4 give the same frames
static constexpr uint32_t FLOPPY_SLOW_SIZE = 0x80000, POWER_TICK = 4; // the usual Amiga 500: 512 KiB of chip RAM and as much in the trapdoor
// Bits of rr_machine_model, and the graphics library's name for the ECS chips.
static constexpr uint32_t ECS = 1, NTSC = 2, CHIP_REV_ECS = 3;
#ifndef RR_AMIGA_ECS
#define RR_AMIGA_ECS 0
#endif
static constexpr size_t FIELD = (size_t)RR_AMIGA_PICTURE_WIDTH * RR_AMIGA_PICTURE_LINES_PAL;
static constexpr char STATE_MAGIC[16] = "RRCHIPS-STATE-8";

// For comparisons with today's games.
static bool like_vamiga() {
    static const bool on = getenv("RR_LIKE_VAMIGA") != nullptr;
    return on;
}

static RrAmigaSession *S; // the hooks of Moira and of the resload layer reach the one session of the process
static void set_ports();
static void set_pace();

#ifdef RR_AMIGA_NATIVE
typedef void (*RrAmigaCode)(void *);
extern "C" RrAmigaCode rr_amiga_lookup(uint32_t pc, uint16_t opcode);
extern "C" uint64_t rr_amiga_native_total, rr_amiga_translated_total, rr_amiga_swept_total, rr_amiga_learned_total, rr_amiga_walked_total, rr_amiga_kick_total;
extern "C" const uint32_t *rr_amiga_run_flags;
extern "C" uint32_t rr_amiga_kick_base, rr_amiga_kick_size;
#define RR_COUNT(name) name
#else
#define RR_COUNT(name) 0
#endif

// ---- memory, without the machine's clock ----------------------------------------------------------------------------------
static uint8_t *at(uint32_t a) {
    a &= 0xFFFFFF;
    if (a < FAST_BASE) return &S->chip[a % S->chip.size()];
    if (a - FAST_BASE < S->fast.size()) return &S->fast[a - FAST_BASE];
    if (a - SLOW_BASE < S->slow.size()) return &S->slow[a - SLOW_BASE];
    if (a >= 0xF80000) return const_cast<uint8_t *>(S->memory.rom) + (a & (S->memory.rom_size - 1));
    return nullptr;
}
static uint8_t peek(void *, uint32_t a) { const uint8_t *p = at(a); return p ? *p : 0; }
static void poke(void *, uint32_t a, uint8_t v) {
    uint8_t *p = (a & 0xFFFFFF) < 0xF80000 ? at(a) : nullptr;
    if (p) *p = v;
}
static uint16_t peek16(uint32_t a) { return (uint16_t)(peek(nullptr, a) << 8 | peek(nullptr, a + 1)); }
static uint32_t peek32(uint32_t a) { return (uint32_t)peek16(a) << 16 | peek16(a + 2); }
static void poke32(uint32_t a, uint32_t v) { for (int k = 0; k < 4; k++) poke(nullptr, a + k, (uint8_t)(v >> (24 - 8 * k))); }
static bool in_ram(uint32_t pc) { return pc < 0xA00000 || (pc >= 0xC00000 && pc < 0xDC0000); }

// ---- the install's files ----------------------------------------------------------------------------------------------------
static std::string utf8(const fs::path &p) { auto u = p.generic_u8string(); return std::string(u.begin(), u.end()); }
static std::string lower(std::string s) { std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return (char)std::tolower(c); }); return s; }
// The guest names its files in ISO-8859-1, the install's names are UTF-8.
static std::string key_of(const char *guest) {
    std::string out;
    for (const unsigned char *c = (const unsigned char *)guest; *c; c++) {
        if (*c < 0x80) out += (char)*c;
        else out += (char)(0xC0 | *c >> 6), out += (char)(0x80 | (*c & 0x3F));
    }
    return lower(out);
}
static std::string to_latin1(const std::string &text) {
    std::string out;
    for (size_t i = 0; i < text.size(); i++) {
        const unsigned char c = (unsigned char)text[i];
        if (c < 0x80) { out += (char)c; continue; }
        const unsigned char next = i + 1 < text.size() ? (unsigned char)text[i + 1] : 0;
        const unsigned code = (c & 0xE0) == 0xC0 ? (unsigned)(c & 0x1F) << 6 | (next & 0x3F) : 0x100;
        out += code < 0x100 ? (char)code : '?'; // beyond ISO-8859-1: no Amiga name can ask for it
        while (i + 1 < text.size() && ((unsigned char)text[i + 1] & 0xC0) == 0x80) i++;
    }
    return out;
}
static int file_cb(void *, const char *name, const uint8_t **data, uint32_t *size) {
    const std::string key = key_of(name);
    if (S->session)
        if (const int saved = S->match.find(key, data, size); saved >= 0) return saved;
    const auto it = S->files.find(key);
    if (it == S->files.end()) return 0;
    *data = it->second.data(), *size = (uint32_t)it->second.size();
    return 1;
}
static int list_cb(void *, uint32_t index, const char **name, uint32_t *size) {
    if (index == 0) {
        S->listing.clear();
        std::map<std::string, uint32_t> all; // a match's saves over the install's files
        for (auto &f : S->files) all[f.first] = (uint32_t)f.second.size();
        S->match.walk([&](const std::string &key, bool removed, const uint8_t *, uint32_t n) {
            if (removed) all.erase(key);
            else all[key] = n;
        });
        for (auto &f : all) {
            const auto shown = S->display.find(f.first);
            S->listing.push_back({to_latin1(shown != S->display.end() ? shown->second : f.first), f.second});
        }
    }
    if (index >= S->listing.size()) return 0;
    *name = S->listing[index].first.c_str(), *size = S->listing[index].second;
    return 1;
}
// The game's view of a file changes only when the disk took the save, as in RR's session.
static int save_cb(void *, const char *name, uint32_t offset, const uint8_t *data, uint32_t size, int whole) {
    const std::string key = key_of(name);
    if (!rr_amiga_savefile::inside_folder(key)) return RR_DOS_WRITE_PROTECTED;
    std::vector<uint8_t> next;
    if (whole) next.assign(data, data + size);
    else {
        const uint8_t *was;
        uint32_t was_size;
        if (file_cb(nullptr, name, &was, &was_size)) next.assign(was, was + was_size);
        if (next.size() < (size_t)offset + size) next.resize((size_t)offset + size, 0);
        std::copy(data, data + size, next.begin() + offset);
    }
    if (S->session) return S->match.put(key, next.data(), (uint32_t)next.size(), false) ? 0 : RR_DOS_DISK_FULL;
    if (S->folder_gone || S->held_files.count(key)) S->held_refused++;
    else if (!rr_amiga_savefile::replace_file(S->save_dir / upath(key), next)) return RR_DOS_DISK_FULL;
    else S->known.put(key, next);
    S->files[key] = std::move(next);
    return 0;
}
static int remove_cb(void *, const char *name) {
    const std::string key = key_of(name);
    if (S->session) {
        if (rr_amiga_savefile::inside_folder(key)) S->match.put(key, nullptr, 0, true);
        return 0;
    }
    S->files.erase(key);
    std::error_code ec;
    if (S->folder_gone || S->held_files.count(key)) S->held_refused++;
    else if (rr_amiga_savefile::inside_folder(key) && (fs::remove(S->save_dir / upath(key), ec), !ec)) S->known.drop(key);
    return 0;
}
// The player's Kickstart 3.x, copied into ExpMem as WHDLoad does; the machine's ROM window shows the copy, with what the slave patches in it.
static void show_kickstart() {
    S->memory.rom = S->kick_size ? at(S->kick_base) : S->rom.data();
#ifdef RR_AMIGA_NATIVE
    rr_amiga_kick_base = S->kick_base, rr_amiga_kick_size = S->kick_size;
#endif
}
static int kick_cb(void *, uint32_t size, uint16_t crc16, const char *, uint32_t to) {
    if (S->kick.size() != size || size != ROM_SIZE || (to & (size - 1)) || !((to >= SLOW_BASE && to + size <= SLOW_BASE + S->slow.size()) || (to >= FAST_BASE && to + size <= FAST_BASE + S->fast.size())))
        return 0;
    memcpy(at(to), S->kick.data(), size);
    if (rr_resload_crc16(&S->rl, to, size) != crc16) return memset(at(to), 0, size), 0;
    S->kick_base = to, S->kick_size = size;
    return show_kickstart(), 1;
}
static FILE *open_file(const char *path, const char *mode) {
#ifdef _WIN32
    return _wfopen(upath(path).c_str(), std::wstring(mode, mode + strlen(mode)).c_str());
#else
    return fopen(path, mode);
#endif
}

// ---- the CPU's instructions ----------------------------------------------------------------------------------------------------
// The instruction at an address, for the conversion: `size` bytes hold it. What was last seen at an address is not looked up again: a loop runs
// the same one millions of times.
static void observe(std::set<std::pair<uint32_t, std::string>> &seen, uint32_t pc, uint32_t size) {
    struct Window { uint32_t pc; uint8_t bytes[16]; };
    static std::vector<Window> last(1u << 16, Window{0xFFFFFFFF, {}});
    Window now{pc, {}}, &was = last[pc >> 1 & 0xFFFF];
    for (uint32_t i = 0; i < size; i++) now.bytes[i] = peek(nullptr, pc + i);
    if (!memcmp(&now, &was, sizeof now)) return;
    was = now;
    char hex[33];
    for (uint32_t i = 0; i < size; i++) snprintf(hex + 2 * i, 3, "%02x", now.bytes[i]);
    seen.insert({pc, hex});
}
static bool instruction_hook(moira::Moira &m, u32 pc, u16 op) {
#ifdef RR_AMIGA_NATIVE
    if (S->native)
        if (const RrAmigaCode run = rr_amiga_lookup(pc, op)) return run(&m), true;
#else
    (void)m, (void)op;
#endif
    S->interpreted++;
    const uint32_t bus = pc & 0xFFFFFF;
    if (S->kick_size && (bus >= 0xF80000 || bus - S->kick_base < S->kick_size)) {
        if (S->observing && bus >= 0xF80000) observe(S->kick_observed, bus, std::min(S->a1200 ? 16u : 12u, 0x1000000 - bus) & ~1u);
        return S->kick_interpreted++, false;
    }
    if (!in_ram(pc)) return false;
    if (S->recorder && S->effects) {
        uint8_t window[16];
        for (uint32_t i = 0; i < 16; i++) window[i] = peek(nullptr, pc + i);
        S->recorder(pc, window, 16);
    }
    if (S->observing) observe(S->observed, pc, S->a1200 ? 16 : 12);
    return false;
}
static void update_hook() { moira::rr_moira_native = S->native || S->observing ? instruction_hook : nullptr; }
static void jump(uint32_t pc) { S->cpu->jump(pc, peek16(pc), peek16(pc + 2)); }

// ---- the start ------------------------------------------------------------------------------------------------------------------
static bool fail(char *error, size_t size, const std::string &why) {
    if (error && size) snprintf(error, size, "%s", why.c_str());
    return false;
}

// The machine as WHDLoad's slave finds it, by RR's boot program: interrupts and DMA off, CIA-B's directions, both event counters running from 0, the
// Blitter's word masks open, every sprite in front of the playfields ($0024 in BPLCON2, as graphics.library leaves it: Alpha-1 counts on it). Written
// straight into the chips, so nothing of a program runs here; then the frame ends, as in RR. Returns its colour clocks.
static int64_t start_machine() {
    RrMachine *m = S->machine;
    (S->a1200 ? rr_machine_init_1200 : rr_machine_init)(m, 0, 0, BOOT_TICK, RR_AMIGA_AUDIO_RATE);
    rr_machine_model(m, S->model);
    set_pace();
    rr_keyboard_init(rr_machine_keyboard(m), 1);
    int64_t clocks = S->a1200 ? BOOT_CLOCKS_1200 : BOOT_CLOCKS; // the 14 MHz CPU is done with it in the first line
    rr_machine_run(m, &S->memory, (uint32_t)clocks), rr_machine_next_frame(m);
    RrCia *a = rr_machine_cia(m, 0), *b = rr_machine_cia(m, 1); // after the clocks: asking for them brings the CIAs up to now
    rr_cia_write(a, 2, 3), rr_cia_write(a, 0, 2);
    rr_cia_write(b, 0, 0xF8), rr_cia_write(b, 1, 0xFF), rr_cia_write(b, 2, 0xC0), rr_cia_write(b, 3, 0xFF);
    for (int reg = 10; reg >= 8; reg--) rr_cia_write(a, (uint8_t)reg, 0), rr_cia_write(b, (uint8_t)reg, 0);
    for (uint16_t reg : {0x044, 0x046}) rr_agnus_write(rr_machine_agnus(m), reg, 0xFFFF);
    rr_machine_video_write(m, 0x104, 0x0024);
    for (bool over = false; !over; clocks++) over = rr_machine_run(m, &S->memory, 1) & 8;
    if (S->model & NTSC && !S->a1200) rr_machine_run(m, &S->memory, NTSC_START), clocks += NTSC_START;
    rr_machine_run(m, &S->memory, 0), rr_machine_take_samples(m), rr_machine_next_frame(m);
    rr_machine_end_overlay(m); // as in RR (docs/AMIGA.md): a slave that makes the overlay's line an input keeps its memory
    return clocks;
}

struct SlaveHeader {
    uint16_t version = 0, flags = 0;
    uint32_t base_mem = 0, exp_size = 0;
};
// The ws_ header in the first hunk; the converter has checked the slave.
static bool read_header(const RrAmigaGame *game, SlaveHeader &h) {
    const uint8_t *slave = game->slave;
    const size_t n = game->slave_size;
    auto be32 = [&](size_t o) -> uint32_t { return o + 4 <= n ? (uint32_t)slave[o] << 24 | (uint32_t)slave[o + 1] << 16 | (uint32_t)slave[o + 2] << 8 | slave[o + 3] : 0; };
    size_t p = 4;
    while (p < n && be32(p)) p += 4 + 4 * (size_t)be32(p);
    p += 4;
    const uint32_t first = be32(p + 4), last = be32(p + 8);
    p += 12 + 4 * (size_t)(last - first + 1) + 8;
    if (p + 36 > n) return false;
    h.version = (uint16_t)(be32(p + 12) >> 16), h.flags = (uint16_t)be32(p + 12), h.base_mem = be32(p + 16);
    const int32_t exp_mem = h.version >= 8 ? (int32_t)be32(p + 32) : 0;
    h.exp_size = exp_mem < 0 ? (uint32_t)-exp_mem : (uint32_t)exp_mem;
    return true;
}

// The Kickstart runs at its ROM address, its names too; a slave that looks a name up only inside ExpMem is let up to the end of the address
// space (RR's session has the reason). movea.l ws_ExpMem(pc),a1; cmpa.l a1,a0; bcs.b; adda.l #size,a1; cmpa.l a1,a0; bcc.b
static void widen_name_check(uint32_t slave, uint32_t size, uint32_t exp_base) {
    for (uint32_t a = slave + 52; a + 18 <= slave + size; a += 2)
        if (peek16(a) == 0x227A && a + 2 + (uint32_t)(int16_t)peek16(a + 2) == slave + 32 && peek16(a + 4) == 0xB1C9 && peek16(a + 6) >> 8 == 0x65 && peek16(a + 8) == 0xD3FC &&
            peek16(a + 14) == 0xB1C9 && peek16(a + 16) >> 8 == 0x64)
            poke32(a + 10, 0x1000000 - exp_base);
}

static bool enter_slave(const RrAmigaGame *game, const SlaveHeader &h, int64_t clocks, char *error, size_t error_size) {
    const uint32_t n = game->slave_size;
    const bool fast = exp_in_fast(h.exp_size, S->a1200);
    const uint32_t exp_base = !h.exp_size ? 0 : fast ? FAST_BASE : SLOW_BASE;
    const uint32_t slave_area = fast ? SLOW_BASE : slow_slave_area(h.exp_size), stack_top = slave_area + 0x7FFF0;
    S->no_keyboard = (h.flags & 0x40) != 0;
    S->resload_table = slave_area + 0x40000;
    if (stack_top >= SLOW_BASE + SLOW_SIZE || h.base_mem > S->chip.size() || n > 0x3F000 || (fast && S->fast.size() < h.exp_size))
        return fail(error, error_size, "The install's memory does not fit the machine's layout (BaseMem, ExpMem or slave too large).");
    const bool clear = (h.flags & 0x1000) != 0;
    for (uint32_t a = 0; a < h.base_mem; a += 4) poke32(a, clear ? 0 : 0xCCCCCCCCu);
    for (uint32_t a = 0; a < h.exp_size; a += 4) poke32(exp_base + a, clear ? 0 : 0xDDDDDDDDu);
    poke32(0, 0), poke32(4, 0xF0000001u);
    for (uint32_t i = 0; i < n; i++) poke(nullptr, slave_area + i, game->slave[i]);
    for (uint32_t k = 0; k < RR_RESLOAD_ENTRIES; k++) poke32(S->resload_table + 4 * k, 0x4E754E71);

    S->host = RrResloadHost{nullptr, peek, poke, file_cb, S->saves || S->session ? save_cb : nullptr, S->saves || S->session ? remove_cb : nullptr, nullptr};
    S->host.list = list_cb;
    if (S->a1200) {
        S->host.kickstart = kick_cb;
        // The 68EC020's instruction cache: emptied by resload_FlushCache and by every load or patch, switched by
        // resload_SetCPU and resload_SetCACR, which leave it empty too (as in RR's session).
        S->host.flush = [](void *) { S->cpu->setCACR(S->cpu->getCACR() | 8); };
        S->host.cacr = [](void *, uint32_t value, uint32_t mask) -> uint32_t {
            const uint32_t old = S->cpu->getCACR() & 3;
            S->cpu->setCACR((((old & ~mask) | (value & mask)) & 0xB) | 8);
            return old;
        };
    }
    S->cpu->whdload_keyboard = S->a1200 && !S->no_keyboard;
    rr_resload_init(&S->rl, &S->host, slave_area, h.version, h.flags);
    if (S->a1200) S->rl.attn_flags = 3, S->rl.chip_rev = 0xF; // a 68020 without an FPU; Alice and Lisa
    for (int k = 0; k < 5; k++) S->rl.custom[k] = game->custom[k];
    S->rl.exp_mem_size = h.exp_size;
    S->rl.scratch = S->resload_table + 0x1000;
    if (S->model & ECS) S->rl.chip_rev = CHIP_REV_ECS;
    if (S->model & NTSC) S->rl.eclock = 715909, S->rl.monitor = 0x00011000;
    S->rl.time_days = 8035, S->rl.time_mins = 12 * 60, S->rl.time_ticks = 0;
    uint32_t regs[16] = {0};
    regs[8] = slave_area, regs[15] = stack_top; // resload_Relocate of the slave over itself
    RrResload boot = S->rl;
    boot.slave_version = 20;
    if (rr_resload_call(&boot, 0x50, regs) != RR_RESLOAD_RETURN) return fail(error, error_size, std::string("Slave relocation: ") + boot.message);
    const uint32_t loader = slave_area + peek16(slave_area + 24); // ws_GameLoader
    if (exp_base) poke32(slave_area + 32, exp_base);
    // ws_keydebug as WHDLoad leaves it, a code no key sends, and no key that quits, both as in RR's session. A slave older than version 4 has neither byte.
    if (h.version >= 4) poke(nullptr, slave_area + 30, RR_RESLOAD_NO_KEY);
    const int unquit = rr_resload_remove_quit_key(&S->rl, (uint32_t)n);
    S->rl.exp_mem = exp_base;
    if (rr_resload_load_slave_kickstart(&S->rl) != RR_RESLOAD_RETURN) return fail(error, error_size, std::string("Kickstart: ") + S->rl.message);
    if (S->rl.kick_loaded) widen_name_check(slave_area, n, exp_base);

    RrGameCpu &cpu = *S->cpu;
    cpu.start(clocks, !S->a1200 ? 0 : S->model & NTSC ? START_CYCLES_1200_NTSC : START_CYCLES_1200); // where RR's boot program, which waits in a loop, leaves the 68EC020
    cpu.setSR(0x2000);
    for (int i = 0; i < 8; i++) cpu.setD(i, 0xD0D0D0D0u + 0x01010101u * (uint32_t)i);
    cpu.setA(0, S->resload_table);
    for (int i = 1; i < 7; i++) cpu.setA(i, 0xA0A0A0A0u + 0x01010101u * (uint32_t)i);
    cpu.setA(7, h.base_mem);
    cpu.setUSP(stack_top - 0x4000);
    jump(loader);
    moira::rr_moira_trap_base = S->resload_table;
    moira::rr_moira_trap_size = 4 * RR_RESLOAD_ENTRIES;
    moira::rr_moira_slave_base = slave_area, moira::rr_moira_slave_size = n; // the slave may have data at an odd address (as in RR's session)
    char line[160];
    snprintf(line, sizeof line, "slave v%u flags %04x base %06x exp %06x@%06x slave %06x loader %06x resload %06x\n", h.version, h.flags, h.base_mem, h.exp_size, exp_base, slave_area, loader, S->resload_table);
    S->log += line;
    if (unquit) snprintf(line, sizeof line, "slave: %d quit key comparison(s) of its own removed\n", unquit), S->log += line;
    return true;
}

// A game on its disks: the machine gets its power with the disk in the drive, and the Kickstart does the rest.
static void switch_on(const RrAmigaGame *game) {
    RrMachine *m = S->machine;
    S->no_keyboard = true; // no WHDLoad under it: its keyboard interrupt is its own business
    S->kick_size = (uint32_t)S->rom.size(), S->kick_base = 0x1000000u - S->kick_size;
    (S->a1200 ? rr_machine_init_1200 : rr_machine_init)(m, 0, 0, POWER_TICK, RR_AMIGA_AUDIO_RATE);
    rr_machine_model(m, S->model);
    set_pace();
    rr_floppy_open(S, game);
    set_ports();
    S->host.read8 = peek, S->host.write8 = poke;
    rr_resload_init(&S->rl, &S->host, 0, 0, 0);
    moira::rr_moira_trap_base = moira::rr_moira_trap_size = 0;
    moira::rr_moira_slave_base = moira::rr_moira_slave_size = 0;
    S->cpu->switch_on();
    // The beam starts at the top of a frame, where the one before it ends: that one is none of the game's. The
    // Amiga 1200 counts it, for the frames to have RR's numbers.
    if (S->a1200) return;
    S->cpu->run(), S->cpu->pending = 0;
    rr_machine_take_samples(m), rr_machine_next_frame(m);
}

extern "C" RrAmigaSession *rr_amiga_open(const RrAmigaGame *game, char *error, size_t error_size) {
    if (S) return fail(error, error_size, "One Amiga session per process."), nullptr;
    if (game->model != RR_AMIGA_MODEL_A500 && game->model != RR_AMIGA_MODEL_A1200) return fail(error, error_size, "This machine is an Amiga 500, with or without the ECS, or an Amiga 1200."), nullptr;
#ifdef RR_CHIPS_MODEL
    if ((game->model == RR_AMIGA_MODEL_A1200) != (RR_CHIPS_MODEL == 1200)) return fail(error, error_size, "This player was built for the other Amiga."), nullptr;
#endif
    const bool floppy = game->disk_count != 0;
    if (game->session && floppy) return fail(error, error_size, "A floppy game has no multiplayer session."), nullptr;
    if (const char *why = floppy ? rr_floppy_refused(game) : nullptr) return fail(error, error_size, why), nullptr;
    SlaveHeader h;
    if (!floppy && !read_header(game, h)) return fail(error, error_size, "The slave's header is truncated."), nullptr;
    S = new RrAmigaSession;
    S->a1200 = game->model == RR_AMIGA_MODEL_A1200;
    const char *ecs = getenv("RR_ECS"); // 0 or 1: against what the game was built for
    S->model = (S->a1200 ? 0 : ecs ? atoi(ecs) != 0 : RR_AMIGA_ECS) | (game->ntsc ? NTSC : 0);
    if (game->ntsc) S->lines = RR_AMIGA_PICTURE_LINES_NTSC;
    if (game->kickstart && game->kickstart_size) S->kick.assign(game->kickstart, game->kickstart + game->kickstart_size);
    for (unsigned i = 0; i < game->file_count; i++) {
        const RrAmigaFile &f = game->files[i];
        S->files[lower(f.name)].assign(f.data, f.data + f.size);
        S->display[lower(f.name)] = f.name;
    }
    S->session = game->session != 0;
    if (S->session) S->match.start();
    if (game->save_dir && *game->save_dir) {
        S->saves = !S->session; // this player's saves go into the match's memory; the folder waits for the host's write at its clean end
        S->save_dir = upath(game->save_dir);
        // A save that another program holds is not an empty one: the game reads the install's own file, and what it saves there stays in memory.
        std::map<std::string, std::vector<uint8_t>> own;
        // A floppy game's saves are its disks' (floppy.cpp), which says when one is held: the folder is read here for its mark alone.
        S->folder_gone = !rr_amiga_savefile::read_folder(S->save_dir, [&](const fs::path &file, std::vector<uint8_t> &&bytes, bool held) {
            const std::string key = lower(utf8(fs::relative(file, S->save_dir)));
            if (held && rr_amiga_savefile::system_file(key)) return; // desktop.ini and its like: no save
            if (held) S->held_files.insert(key), S->held_refused = !floppy;
            else if (S->known.put(key, bytes); S->session) own[key] = std::move(bytes);
            else if (!floppy) S->files[key] = std::move(bytes);
        });
        // In the order of their names, the same on every PC. One that does not fit is left out.
        for (auto &f : own)
            if (rr_amiga_savefile::inside_folder(f.first)) S->match.put(f.first, f.second.data(), (uint32_t)f.second.size(), false);
        if (S->folder_gone) S->held_refused = !floppy;
    }
    S->chip.assign(S->a1200 || h.base_mem > 0x100000 ? 0x200000 : h.base_mem > 0x80000 ? 0x100000 : 0x80000, 0);
    S->slow.assign(!floppy ? SLOW_SIZE : S->a1200 ? 0 : FLOPPY_SLOW_SIZE, 0); // a stock Amiga 1200 has its chip RAM alone
    if (exp_in_fast(h.exp_size, S->a1200)) S->fast.assign(std::min((h.exp_size + 0xFFFF) & ~0xFFFFu, FAST_MAX), 0);
    if (floppy) S->rom.assign(game->kickstart, game->kickstart + game->kickstart_size);
    else S->rom.assign(ROM_SIZE, 0);
    S->samples.assign(2 * SAMPLES, 0);
    S->picture.assign((size_t)RR_AMIGA_PICTURE_WIDTH * RR_AMIGA_PICTURE_MAX_ROWS, 0xFF000000u);
    for (auto *field : {&S->field, &S->held, &S->prior}) field->assign(FIELD, 0);
    S->machine_bytes.assign(rr_machine_size() / 8 + 2, 0);
    S->machine = (RrMachine *)(((uintptr_t)S->machine_bytes.data() + 15) & ~(uintptr_t)15);
    S->image_bytes = S->machine_bytes;
    (S->a1200 ? rr_machine_init_1200 : rr_machine_init)(S->machine, 0, 0, BOOT_TICK, 0), rr_machine_model(S->machine, S->model);
    S->line = rr_machine_picture_width(S->machine);
    if (S->a1200) S->wide.assign(S->line * LINES * 2, 0); // two frames in turn: a CPU kept off the bus may end this one far into the next
    else S->raster.assign(S->line * LINES * 2, 0);
    S->memory = {S->chip.data(), S->slow.data(), S->fast.data(), S->rom.data(), (uint32_t)S->chip.size(), (uint32_t)S->slow.size(), (uint32_t)S->fast.size(), (uint32_t)S->rom.size(),
                 S->a1200 ? nullptr : S->raster.data(), (int16_t(*)[2])S->samples.data(), SAMPLES, 2, nullptr, S->a1200 ? S->wide.data() : nullptr};
    S->cpu = std::make_unique<RrGameCpu>(S->a1200);
    S->cpu->machine = S->machine, S->cpu->memory = &S->memory;
    if (floppy) {
        switch_on(game);
    } else {
        const int64_t clocks = start_machine();
        set_ports();
        if (!enter_slave(game, h, clocks, error, error_size)) return nullptr;
    }
#ifdef RR_AMIGA_NATIVE
    rr_amiga_run_flags = &S->cpu->pending;
#endif
    return S;
}

// RR_CLOCK_BY_CLOCK in the environment: the chips run one clock at a time, to compare a game with itself in stretches.
static void set_pace() { rr_machine_by_clock(S->machine, getenv("RR_CLOCK_BY_CLOCK") != nullptr); }

// ---- inputs ----------------------------------------------------------------------------------------------------------------------
static void set_ports() {
    RrMachine *m = S->machine;
    rr_machine_like_vamiga(m, like_vamiga(), like_vamiga() && !S->port1_joystick);
    if (S->a1200) rr_lisa_habits(rr_machine_lisa(m), like_vamiga() ? 0xff : 0), S->cpu->narrow_kick = like_vamiga() && !S->floppy;
    rr_port_stick(rr_machine_port(m, 1), (uint8_t)(S->joy & 15));
    if (S->port1_joystick) rr_port_stick(rr_machine_port(m, 0), (uint8_t)(S->joy2 & 15));
    const bool fire1 = S->port1_joystick ? S->joy2 & RR_AMIGA_JOY_FIRE : S->mouse_left, second1 = S->port1_joystick ? S->joy2 & RR_AMIGA_JOY_FIRE2 : S->mouse_right;
    const bool fire2 = S->joy & RR_AMIGA_JOY_FIRE, second2 = S->joy & RR_AMIGA_JOY_FIRE2;
    rr_cia_outside(rr_machine_cia(m, 0), (uint8_t)(0xFF ^ fire1 << 6 ^ fire2 << 7), 0xFF);
    rr_paula_buttons(rr_machine_paula(m), (uint16_t)(second1 << 10 | second2 << 14));
    // The pad's order of the buttons: blue (Fire 2), red (Fire), then the session's five in theirs.
    const auto pad = [](unsigned bits) { return (uint8_t)(!!(bits & RR_AMIGA_JOY_FIRE2) | !!(bits & RR_AMIGA_JOY_FIRE) << 1 | (bits & RR_AMIGA_JOY_CD32) / RR_AMIGA_JOY_YELLOW << 2); };
    rr_machine_pad(m, 0, S->cd32_pad && S->port1_joystick, pad(S->joy2)), rr_machine_pad(m, 1, S->cd32_pad, pad(S->joy));
}
extern "C" void rr_amiga_joystick(RrAmigaSession *s, unsigned bits) {
    // Opposite directions at once, which no stick gives, are none.
    for (unsigned both : {3u, 12u}) if ((bits & both) == both) bits &= ~both;
    if (bits != s->joy) s->joy = bits, set_ports();
}
extern "C" void rr_amiga_joystick2(RrAmigaSession *s, unsigned bits) {
    for (unsigned both : {3u, 12u}) if ((bits & both) == both) bits &= ~both;
    if (bits == s->joy2) return;
    // Letting go of one of a CD32 pad's five other buttons is no use of the port (as in RR's session): a click in that very frame keeps it.
    const bool used = ((bits ^ s->joy2) & ~RR_AMIGA_JOY_CD32) || (bits & ~s->joy2);
    s->joy2 = bits;
    if (used && s->port1_mode != RR_AMIGA_PORT1_MOUSE) s->port1_joystick = 1;
    set_ports();
}
extern "C" void rr_amiga_mouse(RrAmigaSession *s, int dx, int dy, int left, int right) {
    const bool buttons = !left != !s->mouse_left || !right != !s->mouse_right;
    s->mouse_left = left != 0, s->mouse_right = right != 0;
    if (s->port1_mode == RR_AMIGA_PORT1_JOYSTICK || !(dx || dy || buttons)) return;
    s->port1_joystick = 0;
    if (dx || dy) rr_port_mouse(rr_machine_port(s->machine, 0), (int8_t)std::clamp(dx, -127, 127), (int8_t)std::clamp(dy, -127, 127));
    set_ports();
}
extern "C" void rr_amiga_port1_mode(RrAmigaSession *s, int mode) {
    s->port1_mode = mode < RR_AMIGA_PORT1_FOLLOW || mode > RR_AMIGA_PORT1_JOYSTICK ? RR_AMIGA_PORT1_FOLLOW : mode;
    if (s->port1_mode != RR_AMIGA_PORT1_FOLLOW) s->port1_joystick = s->port1_mode == RR_AMIGA_PORT1_JOYSTICK;
    s->joy2 = 0, s->mouse_left = s->mouse_right = 0; // what is still held is pressed again by the next frame's inputs, and takes the port if it may (as in RR's session)
    set_ports();
}
extern "C" int rr_amiga_port1_device(RrAmigaSession *s) { return s->port1_joystick; }
extern "C" void rr_amiga_cd32_pad(RrAmigaSession *s, int on) { s->cd32_pad = on != 0, set_ports(); }
extern "C" void rr_amiga_cpu_factor(RrAmigaSession *s, int factor) { s->cpu->speed(factor); }
extern "C" void rr_amiga_keys(RrAmigaSession *s, const uint8_t held[128]) {
    for (unsigned k = 0; k < 128; k++) {
        if (!held[k] == !s->keys[k]) continue;
        // CIA-A's keyboard interrupt is on, as WHDLoad keeps it (RR's session has the reason).
        if (!s->no_keyboard) rr_cia_write(rr_machine_cia(s->machine, 0), 0x0D, 0x88);
        rr_keyboard_key(rr_machine_keyboard(s->machine), (uint8_t)k, held[k] != 0);
        s->keys[k] = held[k] != 0;
    }
}

// Where a row of the picture begins in the machine's.
static size_t first_pixel(const RrAmigaSession *s) { return (s->model ? FIRST_PIXEL_WIDE : FIRST_PIXEL) * (s->a1200 || s->model & ECS ? 2 : 1); }
// ---- a frame -----------------------------------------------------------------------------------------------------------------------
static bool answer_resload() {
    RrAmigaSession *s = S;
    RrGameCpu &cpu = *s->cpu;
    uint32_t regs[16];
    const uint32_t offset = cpu.getPC0() - s->resload_table;
    for (int i = 0; i < 8; i++) regs[i] = cpu.getD(i), regs[8 + i] = cpu.getA(i);
    const int status = rr_resload_call(&s->rl, offset, regs);
    s->calls++;
    char line[160];
    snprintf(line, sizeof line, "%llu %02X %s d0=%08X d1=%08X a0=%06X a1=%06X\n", (unsigned long long)s->frame, offset,
             status == RR_RESLOAD_RETURN ? "ok" : status == RR_RESLOAD_ABORT ? "abort" : "refused", regs[0], regs[1], regs[8], regs[9]);
    s->log += line;
    if (status != RR_RESLOAD_RETURN) {
        s->error = s->rl.message[0] ? s->rl.message : "resload call refused";
        s->quit = status == RR_RESLOAD_ABORT && s->rl.abort_reason[0] == 0xFFFFFFFFu;
        return false;
    }
    for (int i = 0; i < 8; i++) cpu.setD(i, regs[i]);
    for (int i = 0; i < 7; i++) cpu.setA(i, regs[8 + i]);
    cpu.setSR((uint16_t)((cpu.getSR() & ~0x000F) | (regs[0] & 0x80000000u ? 8 : 0) | (regs[0] ? 0 : 4)));
    const uint32_t sp = cpu.getA(7), back = peek32(sp);
    cpu.setA(7, sp + 4);
    jump(back);
    return true;
}
// The 4,096 colours as RR's games show them today: a step of a colour is 16 of 256. A half-brite pixel has half of that.
static uint32_t argb(uint32_t colour) {
    const uint32_t full = (colour & 0xF00) << 12 | (colour & 0x0F0) << 8 | (colour & 0x00F) << 4;
    return 0xFF000000u | (full - (full >> 1 & (0u - (colour >> 15))));
}
// The same for a row, in halves of 16 bits, green with blue and red, of which a processor works out many at once.
static void argb(const uint16_t *from, uint32_t *to, int count) {
    enum { SOME = 64 };
    for (; count > 0; from += SOME, to += SOME, count -= SOME) {
        const int some = std::min<int>(count, SOME);
        uint16_t low[SOME], high[SOME];
        for (int n = 0; n < some; n++) {
            const uint16_t colour = from[n], half = (uint16_t)((int16_t)colour >> 15);
            const uint16_t two = (uint16_t)((colour & 0x0F0) << 8 | (colour & 0x00F) << 4), red = (uint16_t)((colour & 0xF00) >> 4);
            low[n] = (uint16_t)(two - (two >> 1 & half)), high[n] = (uint16_t)(0xFF00 | (red - (red >> 1 & half)));
        }
        for (int n = 0; n < some; n++) to[n] = (uint32_t)high[n] << 16 | low[n];
    }
}
// The mean of two such colours: nothing is lost in a half, their lowest bits are 0.
static uint32_t argb(uint32_t one, uint32_t other) { return 0xFF000000u | ((argb(one) & 0xFFFFFF) >> 1) + ((argb(other) & 0xFFFFFF) >> 1); }
// A row of such means. Two pixels are the same wherever nothing has super high resolution.
static void argb_of_two(const uint16_t *from, uint32_t *to, int count) {
    enum { SOME = 64 };
    for (; count > 0; from += 2 * SOME, to += SOME, count -= SOME) {
        const int some = std::min<int>(count, SOME);
        uint16_t one[SOME], unlike = 0;
        for (int n = 0; n < some; n++) one[n] = from[2 * n], unlike |= from[2 * n] ^ from[2 * n + 1];
        if (!unlike) argb(one, to, some);
        else
            for (int n = 0; n < some; n++) to[n] = argb(from[2 * n], from[2 * n + 1]);
    }
}
// Lisa's picture is in 24 bits already.
static void every_other(const uint32_t *from, uint32_t *to, int count) {
    for (int n = 0; n < count; n++) to[n] = 0xFF000000u | from[2 * n];
}
static uint32_t mean_pixel(uint32_t a, uint32_t b) { return (a & b) + (((a ^ b) & 0xFEFEFEFEu) >> 1); }

// Interlace, as RR shows it (amiga_session.cpp): the field of this frame and the one before make a picture of twice the lines, the long
// field's line first. The other field's lines are kept where this field stands still (it equals the one two frames back) and are the mean
// of their neighbours where it moves. A field alone is shown with its lines doubled. Only the display: the machine draws fields.
static void weave(RrAmigaSession *s, int lof) {
    const size_t w = RR_AMIGA_PICTURE_WIDTH;
    const int lines = s->lines;
    RrFields &seen = s->fields;
    const bool pair = seen.held >= 0 && seen.held != lof && seen.held_frame + 1 == s->frame;
    const bool known = pair && seen.prior == lof && seen.prior_frame + 2 == s->frame;
    const uint32_t *now = s->field.data(), *other = pair ? s->held.data() : now, *before = s->prior.data();
    for (int y = 0; y < lines; y++) {
        uint32_t *own = s->picture.data() + (size_t)(2 * y + !lof) * w, *out = s->picture.data() + (size_t)(2 * y + lof) * w;
        memcpy(own, now + y * w, w * 4), memcpy(out, other + y * w, w * 4);
        if (!known) continue;
        const size_t a = (lof ? y : std::max(y - 1, 0)) * w, b = (lof ? std::min(y + 1, lines - 1) : y) * w;
        for (size_t x = 0; x < w; x++)
            if (now[a + x] != before[a + x] || now[b + x] != before[b + x]) out[x] = mean_pixel(now[a + x], now[b + x]);
    }
    std::swap(s->prior, s->held), std::swap(s->held, s->field);
    seen = {s->frame, seen.held_frame, lof, seen.held};
}

// The part of the picture the game uses, which the player shows: it grows with every window the game opens. A sliver is none, and what
// is open in one frame only does not count: Alien Breed 3D starts with the lines of one screen and goes on with those of the next.
static void note_window(RrAmigaSession *s) {
    uint16_t seen[4];
    rr_machine_take_window(s->machine, seen);
    const int first = s->model & NTSC ? FIRST_LINE_NTSC : FIRST_LINE;
    const int left = std::clamp(seen[0] / 2 - FIRST_PIXEL, 0, RR_AMIGA_PICTURE_WIDTH), right = std::clamp((seen[2] + 1) / 2 - FIRST_PIXEL, 0, RR_AMIGA_PICTURE_WIDTH);
    const int top = std::clamp(seen[1] - first, 0, s->lines), bottom = std::clamp(seen[3] - first, 0, s->lines);
    int (&was)[4] = s->opened, (&view)[4] = s->view;
    const int box[4] = {std::max(left, was[0]), std::max(top, was[1]), std::min(right, was[2]), std::min(bottom, was[3])};
    was[0] = left, was[1] = top, was[2] = right, was[3] = bottom;
    if (box[2] - box[0] < 64 || box[3] - box[1] < 32) return;
    if (!view[2]) view[0] = box[0], view[1] = box[1];
    view[0] = std::min(view[0], box[0]), view[1] = std::min(view[1], box[1]);
    view[2] = std::max(view[2], box[2]), view[3] = std::max(view[3], box[3]);
}

extern "C" int rr_amiga_frame(RrAmigaSession *s) {
    if (!s->error.empty()) return -1;
    if (s->floppy) rr_floppy_before(s);
    RrGameCpu &cpu = *s->cpu;
    try {
        while (!(cpu.pending & RrGameCpu::FRAME_OVER)) {
            cpu.run();
            if (!(cpu.pending & RrGameCpu::TRAPPED)) continue;
            cpu.pending &= ~RrGameCpu::TRAPPED;
            if (!answer_resload()) return -1;
        }
    } catch (std::exception &e) {
        s->error = std::string("The Amiga machine stopped: ") + e.what();
        return -1;
    }
    cpu.pending &= ~RrGameCpu::FRAME_OVER;
    rr_machine_next_frame(s->machine);
    s->frame++;
    if (s->floppy && !rr_floppy_after(s)) return rr_machine_take_samples(s->machine), 0;
    note_window(s);
    const uint32_t count = rr_machine_take_samples(s->machine);
    s->pcm.assign(s->samples.begin(), s->samples.begin() + 2 * count);
    const uint32_t flags = rr_agnus_flags(rr_machine_agnus(s->machine));
    const bool lace = flags & 4;
    // With the ECS Denise, or Lisa, two pixels of super high resolution make one here: their mean, or the first, as RR shows them.
    const int each = s->a1200 || s->model & ECS ? 2 : 1, first = s->model & NTSC ? FIRST_LINE_NTSC : FIRST_LINE;
    const size_t from = first_pixel(s);
    const size_t start = (rr_machine_state(s->machine) >> 4 & 1) * s->line * LINES + from;
    // The end of a row of ours, where the machine's has ended: the start of its next one.
    const size_t beyond = std::max<int64_t>(0, (int64_t)from + RR_AMIGA_PICTURE_WIDTH * each - (int64_t)s->line);
    const auto rows = [&](auto &raster, auto undrawn, auto convert) {
        for (int y = 0; y < s->lines; y++) {
            auto *row = &raster[start + (size_t)(first + y) * s->line];
            uint32_t *out = (lace ? s->field : s->picture).data() + (size_t)y * RR_AMIGA_PICTURE_WIDTH;
            // A frame of 262 or 263 lines (a game that goes to 60 Hz) ends above our last row: a row not drawn since it was last read is black, as in RR.
            if (row[0] == undrawn)
                std::fill_n(out, RR_AMIGA_PICTURE_WIDTH, 0xFF000000u);
            else
                convert(row, out);
            row[0] = undrawn;
            // And the last row that was drawn has no next one to end with.
            if (beyond && row[s->line] == undrawn) std::fill_n(out + RR_AMIGA_PICTURE_WIDTH - beyond, beyond, out[RR_AMIGA_PICTURE_WIDTH - beyond - 1]);
        }
    };
    if (s->a1200)
        rows(s->wide, UNDRAWN_WIDE, [](const uint32_t *row, uint32_t *out) { every_other(row, out, RR_AMIGA_PICTURE_WIDTH); });
    else
        rows(s->raster, UNDRAWN, [&](const uint16_t *row, uint32_t *out) {
            if (each == 1)
                argb(row, out, RR_AMIGA_PICTURE_WIDTH);
            else if (like_vamiga())
                for (int x = 0; x < RR_AMIGA_PICTURE_WIDTH; x++) out[x] = argb(row[2 * x]);
            else
                argb_of_two(row, out, RR_AMIGA_PICTURE_WIDTH);
        });
    s->rows = s->lines << lace;
    if (lace) weave(s, flags >> 3 & 1);
    else s->fields = {};
    if (s->floppy) rr_floppy_shown(s);
    return s->error.empty() ? 0 : -1;
}
extern "C" int rr_amiga_quit(const RrAmigaSession *s) { return s->quit; }
extern "C" unsigned rr_amiga_saves_refused(const RrAmigaSession *s) { return s->held_refused + (s->floppy ? rr_floppy_saves_refused(s) : 0); }
extern "C" int rr_amiga_saves_mark(RrAmigaSession *s, uint64_t *mark) {
    if (s->folder_gone || !s->held_files.empty() || (s->floppy && rr_floppy_held(s))) return 0;
    if (s->floppy) rr_floppy_keep(s);
    *mark = s->known.mark();
    return 1;
}
extern "C" const char *rr_amiga_error(const RrAmigaSession *s) { return s->error.c_str(); }
extern "C" const uint32_t *rr_amiga_picture(const RrAmigaSession *s, int *width, int *height) {
    *width = RR_AMIGA_PICTURE_WIDTH, *height = s->rows;
    return s->picture.data();
}
// The player adds this box to the one the export measured, never makes it smaller, and keeps in the middle what was there (rrhk_amiga.inc).
extern "C" int rr_amiga_viewport(const RrAmigaSession *s, int *x, int *y, int *w, int *h) {
    if (!s->view[2]) return 0;
    *x = s->view[0], *y = s->view[1], *w = s->view[2] - s->view[0], *h = s->view[3] - s->view[1];
    return 1;
}
extern "C" size_t rr_amiga_audio(RrAmigaSession *s, int16_t *pcm, size_t capacity) {
    const size_t n = std::min(capacity, s->pcm.size() / 2);
    memcpy(pcm, s->pcm.data(), n * 4);
    s->pcm.erase(s->pcm.begin(), s->pcm.begin() + (ptrdiff_t)(2 * n));
    return n;
}

// ---- what a frame leaves -----------------------------------------------------------------------------------------------------------
extern "C" uint64_t rr_amiga_frame_count(const RrAmigaSession *s) { return s->frame; }
// Whether any value has one of these bits: many at a time, which a processor does at once, where most of a frame's top is black.
template <class T> static bool any(const T *at, size_t count, T bits) {
    while (count) {
        const size_t some = std::min<size_t>(count, 512);
        T all = 0;
        for (size_t n = 0; n < some; n++) all |= at[n];
        if (all & bits) return true;
        at += some, count -= some;
    }
    return false;
}
extern "C" void rr_amiga_frame_seen(const RrAmigaSession *s, RrAmigaFrameInfo *info) {
    const RrGameCpu &cpu = *s->cpu;
    *info = {};
    info->frame = s->frame, info->pc = cpu.getPC(), info->sr = cpu.getSR();
    for (int i = 0; i < 8; i++) info->d[i] = cpu.getD(i), info->a[i] = cpu.getA(i);
    info->samples = (uint32_t)(s->pcm.size() / 2);
    info->audible = any<int16_t>(s->pcm.data(), s->pcm.size(), -1);
    info->nonblack = any<uint32_t>(s->picture.data(), (size_t)RR_AMIGA_PICTURE_WIDTH * s->rows, 0xFFFFFF);
}
extern "C" void rr_amiga_frame_info(const RrAmigaSession *s, RrAmigaFrameInfo *info) {
    const uint64_t basis = 1469598103934665603ull;
    rr_amiga_frame_seen(s, info);
    info->video = rr_wide_digest(basis, s->picture.data(), (size_t)RR_AMIGA_PICTURE_WIDTH * s->rows * 4);
    info->pcm = rr_wide_digest(basis, s->pcm.data(), s->pcm.size() * 2);
    info->ram = rr_wide_digest(basis, s->chip.data(), s->chip.size());
    for (const auto *more : {&s->slow, &s->fast})
        if (!more->empty()) info->ram = rr_wide_digest(info->ram, more->data(), more->size());
}
extern "C" int rr_amiga_set_native(RrAmigaSession *s, int enabled) {
#ifdef RR_AMIGA_NATIVE
    s->native = enabled != 0;
    return update_hook(), 1;
#else
    return (void)s, !enabled;
#endif
}
extern "C" void rr_amiga_set_observe(RrAmigaSession *s, int enabled) { s->observing = enabled != 0, update_hook(); }
extern "C" void rr_amiga_set_recorder(RrAmigaSession *s, void (*note)(uint32_t, const uint8_t *, unsigned)) { s->recorder = note; }
extern "C" void rr_amiga_side_effects(RrAmigaSession *s, int allowed) { s->effects = allowed != 0; }
extern "C" uint64_t rr_amiga_native_count(const RrAmigaSession *) { return RR_COUNT(rr_amiga_native_total); }
extern "C" uint64_t rr_amiga_translated_count(const RrAmigaSession *) { return RR_COUNT(rr_amiga_translated_total); }
extern "C" uint64_t rr_amiga_swept_count(const RrAmigaSession *) { return RR_COUNT(rr_amiga_swept_total); }
extern "C" uint64_t rr_amiga_learned_count(const RrAmigaSession *) { return RR_COUNT(rr_amiga_learned_total); }
extern "C" uint64_t rr_amiga_walked_count(const RrAmigaSession *) { return RR_COUNT(rr_amiga_walked_total); }
extern "C" uint64_t rr_amiga_interpreted_count(const RrAmigaSession *s) { return s->interpreted; }
extern "C" int rr_amiga_kickstart(const RrAmigaSession *s, uint32_t *size, uint16_t *crc16) {
    if (s->kick_size) *size = s->kick_size, *crc16 = s->floppy ? rr_resload_crc16(&s->rl, s->kick_base, s->kick_size) : s->rl.kick_crc;
    return s->kick_size != 0;
}
extern "C" uint64_t rr_amiga_kickstart_native_count(const RrAmigaSession *) { return RR_COUNT(rr_amiga_kick_total); } // a floppy game's is not translated
extern "C" uint64_t rr_amiga_kickstart_interpreted_count(const RrAmigaSession *s) { return s->kick_interpreted; }
// Nothing of the chips is emulated by events or microprograms here, so RR's counters of those stay empty.
extern "C" void rr_amiga_write_blitter(const RrAmigaSession *, FILE *o) { fputs("{\"left_midway\":0,\"shapes\":[]}", o); }
extern "C" void rr_amiga_write_display(const RrAmigaSession *, FILE *o) {
    fputs("{\"bitplane_lines\":[0,0,0],\"bitplane_words\":[0,0],\"line_pass\":[0,0],\"disk_idle\":[0,0,0,0],\"sprite_slots_left_out\":0}", o);
}
extern "C" long rr_amiga_resload_calls(const RrAmigaSession *s) { return s->calls; }
extern "C" int rr_amiga_write_resload_log(const RrAmigaSession *s, const char *path) {
    FILE *o = open_file(path, "wb");
    if (!o) return 0;
    fwrite(s->log.data(), 1, s->log.size(), o);
    return fclose(o) == 0;
}
extern "C" int rr_amiga_write_memory(const RrAmigaSession *s, const char *path) {
    FILE *o = open_file(path, "wb");
    if (!o) return 0;
    bool ok = true;
    const struct { uint32_t start; const std::vector<uint8_t> &bytes; } regions[] = {{0, s->chip}, {FAST_BASE, s->fast}, {SLOW_BASE, s->slow}};
    for (auto &r : regions) {
        if (r.bytes.empty()) continue;
        for (uint32_t value : {r.start, (uint32_t)r.bytes.size()}) for (int k = 24; k >= 0; k -= 8) fputc((int)(value >> k & 0xff), o);
        ok = fwrite(r.bytes.data(), 1, r.bytes.size(), o) == r.bytes.size() && ok;
    }
    return fclose(o) == 0 && ok;
}
extern "C" int rr_amiga_write_observations(const RrAmigaSession *s, const char *path) {
    FILE *o = open_file(path, "wb");
    if (!o) return 0;
    for (auto &e : s->observed) fprintf(o, "%06x %s\n", e.first, e.second.c_str());
    if (fclose(o) != 0) return 0;
    FILE *k = open_file((std::string(path) + ".kick").c_str(), "wb"); // the Kickstart's, in the same form
    if (!k) return 0;
    for (auto &e : s->kick_observed) fprintf(k, "%06x %s\n", e.first, e.second.c_str());
    return fclose(k) == 0;
}

// ---- snapshots ----------------------------------------------------------------------------------------------------------------------
// The machine is one block of bytes, the memory another: a snapshot is their copy, with the CPU, the resload state and the inputs held; then what is
// shown and nobody computes with: the rows of the next picture already drawn, and the fields of an interlaced screen; then what a match saved, or the disks.
struct SnapHead {
    uint64_t frame;
    uint32_t joy, joy2, chip, slow, fast, machine, rows, match;
    int32_t mouse_left, mouse_right, port1_joystick;
    uint8_t keys[128];
    RrFields fields;
    RrGameCpu::State cpu;
};
// A byte that no field holds is left over from whatever was there: at 0, the same state is the same bytes, in a snapshot and in its digest, on every PC and
// whatever compiler made the game. The machine and `fields` have none (src/bus.h, ALL_NAMED) and the CPU's state is written on zeros; those of the resload
// state, whose C header is not ours alone, are cleared one by one, from the end of a field to the next.
static_assert(std::has_unique_object_representations_v<RrFields>);
template <class A, class B> static void clear_between(const A &field, B &next) {
    char *const from = (char *)(&field + 1);
    memset(from, 0, (size_t)((char *)&next - from));
}
static SnapHead snap_head(RrAmigaSession *s) {
    SnapHead head;
    memset((void *)&head, 0, sizeof head);
    head.fields = s->fields;
    head.frame = s->frame, head.joy = s->joy, head.joy2 = s->joy2, head.mouse_left = s->mouse_left, head.mouse_right = s->mouse_right, head.port1_joystick = s->port1_joystick;
    head.chip = (uint32_t)s->chip.size(), head.slow = (uint32_t)s->slow.size(), head.fast = (uint32_t)s->fast.size(), head.machine = (uint32_t)rr_machine_size(), head.match = (uint32_t)s->match.used;
    memcpy(head.keys, s->keys, sizeof head.keys);
    s->cpu->save(head.cpu);
    return head;
}
// Its gaps are the four below. Another size: look for a new one (-Wpadded), then write the new size here.
static_assert(sizeof(RrResload) == 4936);
static RrResload snap_resload(const RrAmigaSession *s) {
    RrResload rl;
    memcpy((void *)&rl, &s->rl, sizeof rl);
    memset((void *)&rl.host, 0, sizeof rl.host); // addresses of this process: none leaves it, a load keeps its own
    clear_between(rl.kick_loaded, rl.kick_size), clear_between(rl.kick_name, rl.kick_wanted_size), clear_between(rl.kick_wanted_name, rl.kick_wanted_count);
    memset((char *)(&rl.scan_generation + 1), 0, sizeof rl - offsetof(RrResload, scan_generation) - sizeof rl.scan_generation);
    return rl;
}
// What the machine computes with.
template <class S1, class F> static void snap_parts(S1 *s, F &&f) {
    f(s->machine, rr_machine_size());
    f(s->chip.data(), s->chip.size()), f(s->slow.data(), s->slow.size()), f(s->fast.data(), s->fast.size());
}

// The rows of the machine's two pictures. One that was shown has the mark of a row nobody has drawn on (`rr_amiga_frame`), and is black for whoever
// shows it next, whatever it holds. The frame ends at the top of the screen, so few have been drawn since; but a CPU kept off the bus by a long blit
// ends it late, with most of the next picture there. So all of them are kept, and of a row the beam has left only the pixels that are shown (on the
// Amiga 1200 one of two). Two whole frames in one, which no blit but the longest makes, would pass `rows_room`: those rows are black once after a load.
static constexpr uint32_t WHOLE_ROW = 1u << 31;     // in the number of a row: all its pixels follow, not those shown
static size_t row_bytes(const RrAmigaSession *s) { return s->line * (s->a1200 ? 4 : 2); }
static uint8_t *row_at(RrAmigaSession *s, uint32_t row) { return (s->a1200 ? (uint8_t *)s->wide.data() : (uint8_t *)s->raster.data()) + row * row_bytes(s); }
static void mark_undrawn(RrAmigaSession *s, uint32_t row) {
    if (s->a1200) s->wide[row * s->line + first_pixel(s)] = UNDRAWN_WIDE;
    else s->raster[row * s->line + first_pixel(s)] = UNDRAWN;
}
static bool is_undrawn(const RrAmigaSession *s, uint32_t row) {
    return s->a1200 ? s->wide[row * s->line + first_pixel(s)] == UNDRAWN_WIDE : s->raster[row * s->line + first_pixel(s)] == UNDRAWN;
}
static size_t shown_bytes(const RrAmigaSession *s) { return (size_t)RR_AMIGA_PICTURE_WIDTH * (s->a1200 || s->model & ECS ? 4 : 2); }
static uint32_t rows_room(const RrAmigaSession *s) { return (uint32_t)s->lines + 8; }
// Each row a snapshot keeps: one that is shown and drawn on, and whole the ones around the beam, which may have come no further than their first pixels,
// and the one below the picture, whose first pixels end the last row shown.
template <class F> static void drawn_rows(RrAmigaSession *s, F &&f) {
    const int beam = (int)(rr_agnus_beam(rr_machine_agnus(s->machine)) >> 16), first = s->model & NTSC ? FIRST_LINE_NTSC : FIRST_LINE;
    uint32_t kept = 0;
    for (int picture = 0; picture < 2; picture++)
        for (int y = first; y <= first + s->lines && y < LINES; y++)
            if (const uint32_t row = (uint32_t)(picture * LINES + y); (std::abs(y - beam) <= 1 || !is_undrawn(s, row)) && kept < rows_room(s))
                kept++, f(std::abs(y - beam) <= 1 || y == first + s->lines ? row | WHOLE_ROW : row);
}
static size_t row_size(const RrAmigaSession *s, uint32_t row) { return row & WHOLE_ROW ? row_bytes(s) : shown_bytes(s); }
static void put_row(RrAmigaSession *s, uint32_t row, uint8_t *out) {
    uint8_t *const at = row_at(s, row & ~WHOLE_ROW);
    if (row & WHOLE_ROW) memcpy(out, at, row_bytes(s));
    else if (!s->a1200) memcpy(out, at + first_pixel(s) * 2, shown_bytes(s));
    else for (size_t x = 0; x < RR_AMIGA_PICTURE_WIDTH; x++) memcpy(out + 4 * x, at + 4 * (first_pixel(s) + 2 * x), 4);
}
static void take_row(RrAmigaSession *s, uint32_t row, const uint8_t *in) {
    uint8_t *const at = row_at(s, row & ~WHOLE_ROW);
    if (row & WHOLE_ROW) memcpy(at, in, row_bytes(s));
    else if (!s->a1200) memcpy(at + first_pixel(s) * 2, in, shown_bytes(s));
    else for (size_t x = 0; x < RR_AMIGA_PICTURE_WIDTH; x++) memcpy(at + 4 * (first_pixel(s) + 2 * x), in + 4 * x, 4);
}
static size_t fields_bytes(const RrAmigaSession *s, const RrFields &fields) { return fields.held < 0 && fields.prior < 0 ? 0 : (s->held.size() + s->prior.size()) * 4; }
static size_t snap_fixed(const RrAmigaSession *s) { return sizeof(SnapHead) + sizeof(RrResload) + rr_machine_size() + s->chip.size() + s->slow.size() + s->fast.size(); }

extern "C" size_t rr_amiga_snap_bound(RrAmigaSession *s) {
    return snap_fixed(s) + 7 * (4 + row_bytes(s)) + rows_room(s) * (4 + shown_bytes(s)) + (s->held.size() + s->prior.size()) * 4 + (s->floppy ? rr_floppy_snap_bound(s) : s->match.bytes.size());
}
extern "C" size_t rr_amiga_snap_save(RrAmigaSession *s, void *buffer, size_t capacity) {
    if (capacity < rr_amiga_snap_bound(s) || rr_amiga_disk_changing(s)) return 0;
    uint8_t *out = (uint8_t *)buffer + sizeof(SnapHead);
    const auto put = [&](const void *p, size_t size) { if (size) memcpy(out, p, size); out += size; };
    SnapHead head = snap_head(s);
    const RrResload rl = snap_resload(s);
    put(&rl, sizeof rl);
    snap_parts(s, put);
    drawn_rows(s, [&](uint32_t row) { put(&row, 4), put_row(s, row, out), out += row_size(s, row), head.rows++; });
    if (fields_bytes(s, s->fields)) put(s->held.data(), s->held.size() * 4), put(s->prior.data(), s->prior.size() * 4);
    if (s->floppy) out += rr_floppy_snap_save(s, out);
    else put(s->match.bytes.data(), s->match.used);
    memcpy(buffer, &head, sizeof head);
    return (size_t)(out - (uint8_t *)buffer);
}
// An image comes from this process, from a file or from another PC: it is looked at whole before any of it is loaded, and a refused one changes nothing.
static bool snap_fits(RrAmigaSession *s, const SnapHead &head, const uint8_t *image, size_t size) {
    if (head.chip != s->chip.size() || head.slow != s->slow.size() || head.fast != s->fast.size() || head.machine != rr_machine_size()) return false;
    if (!rr_amiga_image::inputs_fit(head.joy, head.joy2, (uint32_t)head.mouse_left, (uint32_t)head.mouse_right, (uint32_t)head.port1_joystick, head.keys)) return false;
    const auto field = [](int32_t which) { return which >= -1 && which <= 1; };
    if (!field(head.fields.held) || !field(head.fields.prior) || !s->cpu->fits(head.cpu)) return false;
    RrResload rl;
    memcpy((void *)&rl, image + sizeof head, sizeof rl);
    const auto ram = [&](uint32_t from, uint32_t bytes) {
        return (from >= FAST_BASE && from - FAST_BASE < s->fast.size() && bytes <= s->fast.size() - (from - FAST_BASE)) ||
               (from >= SLOW_BASE && from - SLOW_BASE < s->slow.size() && bytes <= s->slow.size() - (from - SLOW_BASE));
    };
    if (!rr_amiga_image::resload_fits(s->rl, rl, s->kick.size(), ram)) return false;
    // In a place of its own: the bytes of an image may lie anywhere.
    RrMachine *const machine = (RrMachine *)(((uintptr_t)s->image_bytes.data() + 15) & ~(uintptr_t)15);
    memcpy((void *)machine, image + sizeof head + sizeof rl, rr_machine_size());
    if (!rr_machine_fits(machine, s->machine, &s->memory)) return false;
    // Then the parts whose size the image says.
    size_t at = snap_fixed(s);
    if (head.rows > rows_room(s)) return false;
    for (uint32_t n = 0; n < head.rows; n++) {
        uint32_t row;
        if (size - at < 4) return false;
        memcpy(&row, image + at, 4), at += 4;
        // The pixels shown of a row go on into the next one of its picture: it has to have one.
        const uint32_t place = row & ~WHOLE_ROW;
        if (place >= 2 * LINES || (!(row & WHOLE_ROW) && place % LINES == LINES - 1) || size - at < row_size(s, row)) return false;
        at += row_size(s, row);
    }
    const size_t fields = fields_bytes(s, head.fields);
    if (size - at < fields) return false;
    at += fields;
    return s->floppy ? rr_floppy_snap_fits(s, image + at, size - at) : size - at == head.match && s->match.valid(image + at, head.match);
}
extern "C" int rr_amiga_snap_load(RrAmigaSession *s, const void *buffer, size_t size) {
    if (!buffer || size < snap_fixed(s)) return 0;
    const uint8_t *in = (const uint8_t *)buffer;
    SnapHead head;
    memcpy((void *)&head, in, sizeof head);
    if (!snap_fits(s, head, in, size)) return 0;
    in += sizeof head;
    const auto take = [&](void *p, size_t n) { if (n) memcpy(p, in, n); in += n; };
    if (s->floppy) rr_floppy_leave(s);
    const RrResloadHost host = s->rl.host; // this process's
    take(&s->rl, sizeof s->rl);
    s->rl.host = host;
    snap_parts(s, take);
    for (uint32_t row = 0; row < 2 * LINES; row++) mark_undrawn(s, row);
    for (uint32_t n = 0, row; n < head.rows; n++) take(&row, 4), take_row(s, row, in), in += row_size(s, row);
    if (fields_bytes(s, head.fields)) take(s->held.data(), s->held.size() * 4), take(s->prior.data(), s->prior.size() * 4);
    s->frame = head.frame, s->joy = head.joy, s->joy2 = head.joy2, s->mouse_left = head.mouse_left, s->mouse_right = head.mouse_right, s->port1_joystick = head.port1_joystick;
    memcpy(s->keys, head.keys, sizeof s->keys);
    // A port kept for one device stays its, whatever had it when the snapshot was taken.
    if (s->port1_mode != RR_AMIGA_PORT1_FOLLOW && s->port1_joystick != (s->port1_mode == RR_AMIGA_PORT1_JOYSTICK)) s->port1_joystick = s->port1_mode == RR_AMIGA_PORT1_JOYSTICK, set_ports();
    s->fields = head.fields;
    s->cpu->load(head.cpu);
    if (s->floppy) {
        rr_floppy_snap_load(s, in);
    } else {
        s->match.load(in, head.match);
        // The Kickstart's copy is in the memory restored; a snapshot from before it was loaded has none.
        s->kick_size = s->rl.kick_loaded && s->rl.exp_mem && s->rl.kick_size == s->kick.size() ? s->rl.kick_size : 0;
        s->kick_base = s->kick_size ? s->rl.exp_mem : 0;
        show_kickstart();
    }
    set_pace();
    s->pcm.clear();
    s->error.clear(), s->quit = false;
    return 1;
}
struct StateHead { char magic[16], abi[72], identity[72]; uint64_t size, checksum; };
// `abi`: the build (session/CMakeLists.txt); the model beside it, which a developer may change for the same build (RR_ECS).
static StateHead state_head(uint32_t model, const char *abi, const char *identity, const std::vector<uint8_t> &bytes) {
    StateHead h{};
    memcpy(h.magic, STATE_MAGIC, sizeof h.magic);
    snprintf(h.abi, sizeof h.abi, "%s-%u", abi ? abi : "", (unsigned)model), snprintf(h.identity, sizeof h.identity, "%s", identity ? identity : "");
    h.size = bytes.size();
    h.checksum = rr_wide_digest(1469598103934665603ull, bytes.data(), bytes.size());
    return h;
}
extern "C" int rr_amiga_state_save(RrAmigaSession *s, const char *path, const char *abi, const char *identity) {
    std::vector<uint8_t> bytes(rr_amiga_snap_bound(s));
    bytes.resize(rr_amiga_snap_save(s, bytes.data(), bytes.size()));
    if (bytes.empty()) return 4; // a disk is being changed: the drive is empty for two seconds
    const StateHead head = state_head(s->model, abi, identity, bytes);
    const std::string temporary = std::string(path) + ".tmp";
    FILE *f = open_file(temporary.c_str(), "wb");
    if (!f) return 4;
    bool ok = fwrite(&head, sizeof head, 1, f) == 1 && fwrite(bytes.data(), 1, bytes.size(), f) == bytes.size();
    ok = fclose(f) == 0 && ok;
    std::error_code ec;
    if (ok) fs::rename(upath(temporary), upath(path), ec);
    if (ok && !ec) return 0;
    fs::remove(upath(temporary), ec);
    return 4;
}
extern "C" int rr_amiga_state_load(RrAmigaSession *s, const char *path, const char *abi, const char *identity) {
    FILE *f = open_file(path, "rb");
    if (!f) return 1;
    StateHead head{};
    std::vector<uint8_t> bytes;
    const StateHead mine = state_head(s->model, abi, identity, {});
    const bool whole = fread(&head, sizeof head, 1, f) == 1;
    const bool ours = whole && !memcmp(head.magic, mine.magic, sizeof head.magic) && !memcmp(head.abi, mine.abi, sizeof head.abi) && !memcmp(head.identity, mine.identity, sizeof head.identity);
    if (ours && head.size <= rr_amiga_snap_bound(s)) bytes.resize(head.size);
    const bool ok = ours && !bytes.empty() && fread(bytes.data(), 1, bytes.size(), f) == bytes.size() && fgetc(f) == EOF;
    fclose(f);
    if (whole && !ours) return 2;
    if (!ok || state_head(s->model, abi, identity, bytes).checksum != head.checksum) return 3;
    return rr_amiga_snap_load(s, bytes.data(), bytes.size()) ? 0 : 3;
}
// Of what the machine computes with, and of a match's saves: what is only shown is not compared between two PCs.
extern "C" uint64_t rr_amiga_digest(RrAmigaSession *s) {
    if (rr_amiga_disk_changing(s)) return 0;
    const SnapHead head = snap_head(s);
    const RrResload rl = snap_resload(s);
    uint64_t h = rr_wide_digest(1469598103934665603ull, &head, sizeof head);
    h = rr_wide_digest(h, &rl, sizeof rl);
    snap_parts(s, [&](const void *p, size_t size) { if (size) h = rr_wide_digest(h, p, size); });
    return s->match.used ? rr_wide_digest(h, s->match.bytes.data(), s->match.used) : h;
}
// The match's saves as one image, those of the host in their place, and the host's written back at the match's clean end (amiga_match_saves.h).
extern "C" size_t rr_amiga_session_save(RrAmigaSession *s, void *out, size_t capacity) { return s->session ? s->match.image(out, capacity) : 0; }
extern "C" int rr_amiga_session_save_put(RrAmigaSession *s, const void *in, size_t size) { return s->session && s->match.take(in, size); }
extern "C" int rr_amiga_session_save_commit(RrAmigaSession *s, int *changed) {
    bool wrote = false;
    const bool ok = s->session && !s->save_dir.empty() && !s->folder_gone && s->match.commit(s->save_dir, s->held_files, &wrote);
    if (changed && wrote) *changed = 1;
    return ok;
}
