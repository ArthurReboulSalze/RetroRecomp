// The Rust Agnus and Denise against vAmiga's, pixel by pixel, on random screens (MIT). vAmiga is only driven and observed.
#include "oracle.h"
#include "rr_amiga_chipset.h"

#include <string>
using namespace vamiga;
struct Rnd {
    uint64_t s;
    uint32_t operator()() {
        s ^= s << 13;
        s ^= s >> 7;
        s ^= s << 17;
        return (uint32_t)(s >> 16);
    }
    uint32_t operator()(uint32_t n) { return (*this)() % n; }
};
struct Write {
    uint64_t at;
    uint16_t reg, value;
};
static size_t RAM = 1024 * 1024;
static Oracle o;
static RrAgnus *agnus;
static RrDenise *denise;
static std::vector<u8> ram(RAM);
static bool clx, fault, ecs;
static const int show = getenv("LINE") ? (int)strtol(getenv("LINE"), 0, 16) : -1; // print the writes of this line
static uint64_t clocks, pixels, collisions, bus_differs, modes_twice, window_early, past_the_end, sprite_ties;
#include "colours.h"

// Dual playfield, hold and modify, or neither.
static int mode_of(int con0) { return con0 & 0x400 ? 1 : (con0 & 0x8c00) == 0x800 ? 2 : 0; }


static std::string run(const std::vector<Write> &writes, uint64_t length) {
    static u16 row[2][1824]; // on the ECS, super high resolution pixels
    const int top = o.ntsc ? 21 : 27, bottom = o.ntsc ? 261 : 312;
    int length_of[2] = {908, 908};
    Agnus &a = *o.agnus;
    size_t n = 0;
    char why[200];
    RrBus bus{0, 0, 0, 0x1fe};
    bool whole = false, due = false, dual = false, aside = false, fine = false, turned = false, far = false;
    int h = 0, v = 0, planes = 0, mode = 0, modes = 0, con0_writes = 0, early = -1, attached = 0;
    int tied = -1;
    uint64_t tied_until = 0, pairs_until = 0, far_until = 0;
    u16 seen = 0;
    for (uint64_t t = 0; t < length; t++) {
        const Write *cpu = nullptr;
        for (; n < writes.size() && writes[n].at == t; n++) {
            cpu = &writes[n];
            o.poke(cpu->reg, cpu->value);
            rr_agnus_write(agnus, cpu->reg, cpu->value);
            rr_denise_write(denise, cpu->reg, fault && cpu->reg == 0x102 ? cpu->value ^ 1 : cpu->value);
        }
        // A CPU write belongs to the clock that has just passed: Denise draws it now that its writes are known.
        if (due && ecs)
            rr_denise_clock_fine(denise, (u16)h, bus.reg, bus.data, &row[v & 1][8 * h]);
        else if (due)
            rr_denise_clock(denise, (u16)h, bus.reg, bus.data, &row[v & 1][4 * h]);
        due = true;
        o.clock();
        rr_agnus_clock(agnus, ram.data(), RAM, &bus);
        clocks++;
        h = (int)a.pos.h, v = (int)a.pos.v;
        if (show >= 0 && v == show && bus.reg != 0x1fe && !(bus.reg >= 0x110 && bus.reg < 0x11c)) printf("[%x %03x=%04x] ", h, bus.reg, bus.data);
        if (show >= 0 && v == show && cpu) printf("[%x cpu %03x=%04x] ", h, cpu->reg, cpu->value);
        length_of[v & 1] = 4 * (h + 1);
        const int own = (int)a.busOwner[h];
        if (own != (int)bus.owner || (own > 2 && own != 26 && bus.address != 0xffffffff && a.busData[h] != bus.data)) {
            bus_differs++; // Agnus's own check looks at these
            return "";
        }
        if (h == 0) {
            whole = v > 0;
            if (planes) planes++;
        }
        if (own == 8 && !planes) planes = 1;
        const bool comparable =
            v > top && v < bottom && whole && t > 3000 && planes != 2; // vAmiga's window starts open: its first line shows it

        // ---- where the reference is left on purpose

        // After a line's first BPLCON0 write it draws all the rest in the mode of the last one.
        // Nor does it say what becomes of a word that is on its way when super high resolution begins or ends.
        if (h == 0x12) aside = modes > 1 || turned, turned = false, con0_writes = modes = 0;
        for (int con0 : {bus.reg == 0x100 ? bus.data : -1, cpu && cpu->reg == 0x100 ? cpu->value : -1}) {
            if (con0 < 0) continue;
            dual = con0 & 0x400;
            if (ecs && fine != bool(con0 & 0x40)) fine = !fine, turned = true;
            if (!con0_writes++)
                mode = mode_of(con0), modes = 1;
            else if (mode_of(con0) != mode)
                modes = 2;
        }
        // For windows that open left of the picture it decides when the line begins.
        if (h >= 0x10 && h <= 0x26 && (bus.reg == 0x8e || (n && writes[n - 1].reg == 0x8e && writes[n - 1].at + 1 >= t))) early = v;
        // Nor does it carry a window over the end of a line as the comparators do, while the start of the window goes to the far right or comes back.
        for (const auto &[reg, value] : {std::pair<int, int>{bus.reg, bus.data}, cpu ? std::pair<int, int>{cpu->reg, cpu->value} : std::pair<int, int>{0, 0}})
            if (reg == 0x1e4 || reg == 0x8e || reg == 0x90) {
                const bool now = reg == 0x1e4 && value & 0x20;
                if (far || now) far_until = t + 454;
                far = now;
                if (reg == 0x1e4 && h >= 0x10 && h <= 0x26) early = v;
            }
        // A sprite's control word written just before Agnus fetches the sprite's data wins over the data.
        const auto sprite_word = [](int reg, int word) { return reg >= 0x140 && reg < 0x180 && (reg & 4) == word; };
        if (sprite_word(bus.reg, 4) && (bus.reg - 0x140) >> 3 == tied && t <= tied_until) {
            sprite_ties++;
            return "";
        }
        const bool control = sprite_word(bus.reg, 0) && bus.reg & 2;
        for (int reg : {own == 24 ? (int)bus.reg : 0, cpu ? (int)cpu->reg : 0})
            if (sprite_word(reg, 0) && reg & 2) tied = (reg - 0x140) >> 3, tied_until = t + 5;
        // It finds the collisions of an attached pair by colour and priority, which the published rule does not know.
        if (control) attached = (attached & ~(1 << ((bus.reg - 0x140) >> 3))) | (bus.data >> 7 & 1) << ((bus.reg - 0x140) >> 3);
        if (attached & 0xaa) pairs_until = t + 454;

        // ---- the line before this one

        if (h == 0x12 && clx) seen = rr_denise_collisions(denise);
        if (h != 0x20) continue;
        const int line = v - 1;
        const u16 theirs = clx ? o.amiga->denise.peekCLXDAT() : (u16)0;
        if (clx && t > pairs_until && !aside && comparable) {
            collisions++;
            // In dual playfield it wants the even planes to match too wherever playfield 1 is in front.
            if ((theirs ^ seen) & (dual ? 0xffe1 : 0xffff)) {
                snprintf(why, sizeof why, "line %x CLXDAT vA %04x ru %04x", line, theirs, seen);
                return why;
            }
        }
        if (aside || line == early || t < far_until) {
            if (v > top && v < bottom) (aside ? modes_twice : window_early)++;
            continue;
        }
        if (!comparable) continue;
        const u64 *p = o.amiga->denise.pixelEngine.workingPtr(line);
        const int long_line = length_of[line & 1];
        auto mine = [&](int c) { return c + SHIFT < long_line ? row[line & 1][c + SHIFT] : row[v & 1][c + SHIFT - long_line]; };
        // The reference writes its super high resolution colours as 55, aa and ff: the high half of each gun says it all.
        const u32 GUNS = 0xf0f0f0;
        auto same = [&](int c) {
            if (!ecs) return p[c] == texel_of(mine(c));
            const int at = c + SHIFT < long_line ? 2 * (c + SHIFT) : 2 * (c + SHIFT - long_line);
            const u16 *q = &row[(c + SHIFT < long_line ? line : v) & 1][at];
            return !(((u32)p[c] ^ (u32)texel_of(q[0])) & GUNS) && !(((u32)(p[c] >> 32) ^ (u32)texel_of(q[1])) & GUNS);
        };
        int first = 0, bad = 0;
        for (int c = FIRST; c < END; c++, pixels++)
            if (!same(c) && !bad++) first = c;
        if (bad && first >= WRAPPED)
            past_the_end++; // sprites there, which the reference never draws
        else if (bad) {
            snprintf(why, sizeof why, "line %x column %d: %d pixels", line, first, bad);
            if (ecs && getenv("V"))
                for (int c = first - 3; c < first + (getenv("W") ? atoi(getenv("W")) : 12); c++) {
                    const int at = c + SHIFT < long_line ? 2 * (c + SHIFT) : 2 * (c + SHIFT - long_line);
                    const u16 *q = &row[(c + SHIFT < long_line ? line : v) & 1][at];
                    printf(" %d %06x.%06x %03x.%03x\n", c, (u32)p[c] & 0xffffff, (u32)(p[c] >> 32) & 0xffffff, q[0], q[1]);
                }
            return why;
        }
    }
    return "";
}
#include "denise_scenes.h"

int main(int argc, char **argv) {
    const int kind = argc > 1 ? atoi(argv[1]) : 0;
    const uint64_t count = argc > 2 ? strtoull(argv[2], 0, 10) : 50, first = argc > 3 ? strtoull(argv[3], 0, 10) : 0;
    clx = argc > 4 && !strcmp(argv[4], "collisions");
    fault = argc > 4 && !strcmp(argv[4], "fault"); // the Rust side gets a wrong scroll, to see that the check notices
    // Kinds 10 to 15: the same six on the ECS; 20 to 25: on the ECS in NTSC.
    o.ecs = ecs = kind >= 10;
    o.ntsc = kind >= 20;
    if (ecs) ram.resize(RAM *= 2);
    o.start();
    o.restart();
    calibrate(o);
    agnus = (RrAgnus *)calloc(1, rr_agnus_size());
    denise = (RrDenise *)calloc(1, rr_denise_size());
    uint64_t differ = 0;
    for (uint64_t i = first; i < first + count; i++) {
        Rnd r{(i + 1) * 0x9e3779b97f4a7c15ull + kind};
        for (int k = 0; k < 4; k++)
            r();
        o.restart();
        for (Opt x : {Opt::DENISE_CLX_SPR_SPR, Opt::DENISE_CLX_SPR_PLF, Opt::DENISE_CLX_PLF_PLF})
            if (clx) o.emu.set(x, 1);
        rr_agnus_init(agnus, (uint16_t)o.agnus->pos.v, (uint16_t)o.agnus->pos.h);
        rr_denise_init(denise);
        if (ecs) rr_denise_kind(denise, 3);
        if (o.ntsc) rr_agnus_write(agnus, 0x1dc, 0);
        std::string note;
        uint64_t length = 0;
        const auto writes = scene(kind % 10, r, length, note);
        memcpy(o.ram(), ram.data(), RAM);
        const std::string bad = run(writes, length);
        if (!bad.empty() && differ++ < 8) printf("%llu: %s\n    %s\n", (unsigned long long)i, bad.c_str(), note.c_str());
    }
    printf("{\"kind\":%d,\"scenes\":%llu,\"differ\":%llu,\"pixels\":%llu", kind, (unsigned long long)count, (unsigned long long)differ,
           (unsigned long long)pixels);
    const std::pair<const char *, uint64_t> rest[] = {{"collision_lines", collisions},      {"stopped_agnus", bus_differs},
                                                      {"stopped_sprite_tie", sprite_ties},  {"lines_two_modes", modes_twice},
                                                      {"lines_window_early", window_early}, {"lines_past_the_end", past_the_end}};
    for (const auto &[name, value] : rest)
        printf(",\"%s\":%llu", name, (unsigned long long)value);
    puts("}");
    fflush(stdout);
    std::_Exit(differ ? 1 : 0);
}
