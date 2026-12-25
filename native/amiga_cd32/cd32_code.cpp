// The code the CD32 runs (see cd32_code.h). Original Retro-Recomp code, MIT; the Core it hooks is MPL-2.0.
#include "vaconfig.h"
#include "Emulator.h"
#include "Amiga.h"

#include "cd32_code.h"
#include "cd_board.h"

#include <cstdio>
#include <stdexcept>

using namespace vamiga;

// The Core's hooks (retrorecomp/amiga_vamiga.py).
namespace vamiga::moira { extern bool (*rr_moira_native)(Moira &, u32 pc, u16 opcode); }
namespace vamiga { extern void (*(*rr_blit_begin)(u16 con0, u16 con1, u32 size))(void *); extern u64 rr_blit_left_midway; }

#ifdef RR_CD32_NATIVE
// What the generator writes for a game: its instructions, their counters and its blits.
typedef void (*RrAmigaCode)(void *);
typedef struct { uint16_t con0, con1; RrAmigaCode run; } RrAmigaBlitShape;
extern "C" {
RrAmigaCode rr_amiga_lookup(uint32_t pc, uint16_t opcode);
extern uint64_t rr_amiga_native_total, rr_amiga_translated_total, rr_amiga_swept_total, rr_amiga_kick_total;
extern const uint32_t *rr_amiga_run_flags;
extern uint32_t rr_amiga_kick_base, rr_amiga_kick_size;
extern const RrAmigaBlitShape rr_amiga_blit_shapes[];
extern const unsigned rr_amiga_blit_shape_count;
}
#endif

namespace rr_cd32 {

static Code *the_code = nullptr;

Code::Code(Amiga &machine) : amiga(machine) {
    if (the_code) throw std::logic_error("One Amiga CD32 per process.");
    the_code = this;
#ifdef RR_CD32_NATIVE
    rr_amiga_run_flags = amiga.rrRunFlags();
    rr_amiga_native_total = rr_amiga_translated_total = rr_amiga_swept_total = rr_amiga_kick_total = 0;
    rr_amiga_kick_base = model.extended;                      // counted with the Kickstart, whose window the generator knows
    rr_amiga_kick_size = (uint32_t)model.rom_bytes;
    for (unsigned n = 0; n < rr_amiga_blit_shape_count; n++)
        shapes[(uint32_t)rr_amiga_blit_shapes[n].con0 << 16 | rr_amiga_blit_shapes[n].con1].run = rr_amiga_blit_shapes[n].run;
#endif
    rr_blit_begin = [](u16 con0, u16 con1, u32 size) { return the_code->blit(con0, con1, size); };
}

Code::~Code() {
    moira::rr_moira_native = nullptr;
    rr_blit_begin = nullptr;
    the_code = nullptr;
}

void Code::update() {
    moira::rr_moira_native = is_native || observing ? [](moira::Moira &m, u32 pc, u16 opcode) { return the_code->instruction(&m, pc, opcode); }
                                                    : (bool (*)(moira::Moira &, u32, u16))nullptr;
}

bool Code::native(bool on) {
#ifdef RR_CD32_NATIVE
    is_native = on;
    update();
    return true;
#else
    return !on;
#endif
}

void Code::observe(bool on) { observing = on; update(); }

bool Code::instruction([[maybe_unused]] void *cpu, uint32_t pc, uint16_t opcode) {
#ifdef RR_CD32_NATIVE
    if (is_native) if (RrAmigaCode run = rr_amiga_lookup(pc, opcode)) { run(cpu); return true; }
#endif
    pc &= 0xFFFFFF;                                     // 24 address lines
    const uint32_t CHIP = (uint32_t)amiga.mem.chipRamSize(), EXTENDED = model.extended, ROM = (uint32_t)model.rom_bytes;
    const uint8_t *from = nullptr;
    uint32_t left = 0;
    if (pc < CHIP) { game++; from = amiga.mem.chip + pc; left = CHIP - pc; }
    else {
        rom++;
        if (pc >= 0x1000000 - ROM) { from = amiga.mem.rom + (pc & (ROM - 1)); left = 0x1000000 - pc; }
        else if (pc >= EXTENDED && pc < EXTENDED + ROM) { from = amiga.mem.ext + (pc - EXTENDED); left = EXTENDED + ROM - pc; }
    }
    /* An odd address is a program that crashed (Alien Breed 3D does it on purpose after a wrong code of its manual): no native code is made there. */
    if (pc & 1) left = 0;
    if (observing && left >= 16) {
        std::pair<uint32_t, std::array<uint8_t, 16>> one{pc, {}};
        std::copy_n(from, 16, one.second.begin());
        seen.insert(one);
    }
    if (recorder && pc < CHIP && left >= 16 && told.insert((uint64_t)pc << 16 | opcode).second) recorder(pc, from, 16);
    return false;
}

void (*Code::blit(uint16_t con0, uint16_t con1, uint32_t size))(void *) {
    Shape &shape = shapes[(uint32_t)(con0 & 0x0FFF) << 16 | (con1 & 0x001F)];
    if (shape.run && is_native) { shape.native_blits++; shape.native_words += size; return shape.run; }
    shape.blits++;
    shape.words += size;
    return nullptr;
}

Counts Code::counts() const {
    Counts c;
    c.game_interpreted = game;
    c.rom_interpreted = rom;
#ifdef RR_CD32_NATIVE
    c.rom_native = rr_amiga_kick_total;
    c.game_native = rr_amiga_native_total - rr_amiga_kick_total;
    c.swept = rr_amiga_swept_total;
    c.translated = rr_amiga_translated_total;
#endif
    return c;
}

static std::FILE *create(const std::string &path) {
    std::FILE *out = std::fopen(path.c_str(), "wb");
    if (!out) throw std::runtime_error("cannot write " + path);
    return out;
}

void Code::write_observations(const std::string &path) const {
    std::FILE *out = create(path);
    for (const auto &[pc, bytes] : seen) {
        std::fprintf(out, "%06x ", pc);
        for (uint8_t byte : bytes) std::fprintf(out, "%02x", byte);
        std::fputc('\n', out);
    }
    if (std::fclose(out)) throw std::runtime_error("cannot write " + path);
}

void Code::write_blitter(const std::string &path) const {
    std::FILE *out = create(path);
    std::fprintf(out, "{\"left_midway\":%llu,\"shapes\":[", (unsigned long long)rr_blit_left_midway);
    const char *comma = "";
    for (const auto &[key, shape] : shapes) {
        std::fprintf(out, "%s[%u,%u,%d,%llu,%llu,%llu,%llu]", comma, key >> 16, key & 0xFFFF, shape.run != nullptr, (unsigned long long)shape.native_blits,
                     (unsigned long long)shape.native_words, (unsigned long long)shape.blits, (unsigned long long)shape.words);
        comma = ",";
    }
    std::fputs("]}\n", out);
    if (std::fclose(out)) throw std::runtime_error("cannot write " + path);
}

}
