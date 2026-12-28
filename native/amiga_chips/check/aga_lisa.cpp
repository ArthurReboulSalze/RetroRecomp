// Our Alice and Lisa against vAmiga's, pixel by pixel, on random screens (MIT). vAmiga is only driven and observed.
#include "aga_colours.h"
#include "aga_oracle.h"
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
constexpr size_t RAM = 2048 * 1024;
static Oracle o;
static RrAgnus *agnus;
static RrLisa *lisa;
static std::vector<u8> ram(RAM);
static bool clx, fault;
static int wide;
static uint64_t clocks, pixels, collisions, bus_differs, modes_twice, window_early, past_the_end, sprite_ties;
// Dual playfield, hold and modify, or neither.
static int mode_of(int con0) { return con0 & 0x400 ? 1 : (con0 & 0xc00) == 0x800 ? 2 : 0; }


// The colour behind a pixel of vAmiga's, the nearest to ours that its monitor shows so (for reading a difference).
static u32 colour_behind(u32 theirs, u32 near) {
    if (same(o, theirs, near) || !getenv("SLOW")) return theirs;
    u32 best = 0xffffffff;
    int least = 1 << 30;
    for (u32 c = 0; c < 0x1000000; c++) {
        const int r = (int)(c >> 16) - (int)(near >> 16), g = (int)(c >> 8 & 255) - (int)(near >> 8 & 255), b = (int)(c & 255) - (int)(near & 255);
        const int far = r * r + g * g + b * b;
        if (far < least && texel_of(o, c) == theirs) best = c, least = far;
    }
    return best;
}
static std::vector<std::string> heard;
// The number of the colour register a pixel of vAmiga's shows ("h": at half strength), -1 if none does.
static u32 table[256];
static std::string number_of(u32 theirs) {
    char t[20] = "-1";
    for (int k = 0; k < 512; k++)
        if (texel_of(o, k < 256 ? table[k] : table[k - 256] >> 1 & 0x7f7f7f) == theirs) {
            snprintf(t, sizeof t, k < 256 ? "%x" : "h%x", k & 255);
            break;
        }
    return t;
}
static std::string run(const std::vector<Write> &writes, uint64_t length) {
    static u32 row[2][LINE + 8];
    const int top = o.ntsc ? 21 : 27, bottom = o.ntsc ? 261 : 312;
    int length_of[2] = {LINE, LINE};
    Agnus &a = *o.agnus;
    size_t n = 0;
    char why[200];
    RrBus bus{0, 0, 0, 0x1fe, {}, 1};
    bool whole = false, due = false, dual = false, aside = false;
    int h = 0, v = 0, planes = 0, mode = 0, modes = 0, con0_writes = 0, early = -1, attached = 0;
    int tied = -1, last_con0 = 0, last_con4 = 0x11, last_con3 = 0xc00;
    bool broken = false;
    uint64_t tied_until = 0, pairs_until = 0;
    u16 seen = 0;
    mode = 0;
    for (uint64_t t = 0; t < length; t++) {
        const Write *cpu = nullptr;
        for (; n < writes.size() && writes[n].at == t; n++) {
            cpu = &writes[n];
            o.poke(cpu->reg, cpu->value);
            rr_agnus_write(agnus, cpu->reg, cpu->value);
            static int bank;
            if (cpu->reg == 0x106) bank = cpu->value;
            if (cpu->reg >= 0x180 && cpu->reg < 0x1c0) {
                u32 &c = table[(bank >> 13) * 32 + (cpu->reg - 0x180) / 2];
                const u32 n = (cpu->value & 0xf00) << 8 | (cpu->value & 0xf0) << 4 | (cpu->value & 15);
                c = bank & 0x200 ? (c & 0xf0f0f0) | n : n * 0x11;
            }
            rr_lisa_write(lisa, cpu->reg, fault && cpu->reg == 0x102 ? cpu->value ^ 1 : cpu->value);
        }
        // A CPU write belongs to the clock that has just passed: Denise draws it now that its writes are known.
        if (getenv("V"))
            for (int k = 0; k < 2; k++) {
                const int reg = k ? cpu ? cpu->reg : 0x1fe : bus.owner == 24 ? bus.reg : 0x1fe;
                if (reg == 0x1fe) continue;
                char line[60];
                snprintf(line, sizeof line, "%x:%x%s %03x=%04x ", v, h, k ? "cpu" : "", reg, k ? cpu->value : bus.data);
                heard.push_back(line);
                if (heard.size() > 12) heard.erase(heard.begin());
            }
        if (due) rr_lisa_clock(lisa, (u16)h, &bus, &row[v & 1][8 * h]);
        due = true;
        o.clock();
        rr_agnus_clock(agnus, ram.data(), RAM, &bus);
        clocks++;
        h = (int)a.pos.h, v = (int)a.pos.v;
        length_of[v & 1] = 8 * (h + 1);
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

        // It draws a line's sprites at its end, with the palette BPLCON4 then names.
        for (int con4 : {bus.reg == 0x10c ? bus.data : -1, cpu && cpu->reg == 0x10c ? cpu->value : -1}) {
            if (con4 < 0) continue;
            broken |= (con4 ^ last_con4) & 0xff;
            last_con4 = con4;
        }
        // And playfield 2 with the last offset of BPLCON3, the sprites with its last resolution.
        for (int con3 : {bus.reg == 0x106 ? bus.data : -1, cpu && cpu->reg == 0x106 ? cpu->value : -1}) {
            if (con3 < 0) continue;
            broken |= (con3 ^ last_con3) & 0x1ce2;
            last_con3 = con3;
        }
        // After a line's first BPLCON0 write it draws all the rest in the mode of the last one.
        if (h == 0x12) aside = modes > 1 || broken, broken = false, con0_writes = modes = 0;
        for (int con0 : {bus.reg == 0x100 ? bus.data : -1, cpu && cpu->reg == 0x100 ? cpu->value : -1}) {
            if (con0 < 0) continue;
            dual = con0 & 0x400;
            // A new resolution in the middle of the picture: how the pixels already on their way are shown differs in a few places.
            if (((con0 ^ last_con0) & 0x8040) && h > 0x28 && h < 0xe0) broken = true;
            if (((con0 ^ last_con0) & 1) && last_con3 & 0x22) broken = true; // the same for the border
            // With wide fetches it takes a new number of planes (or a new scroll) in the middle of the words already there; Amiberry and we with the
            // next words.
            if (wide && ((con0 ^ last_con0) & 0x7010) && h > 0x28 && h < 0xe0) broken = true;
            last_con0 = con0;
            if (!con0_writes++)
                mode = mode_of(con0), modes = 1;
            else if (mode_of(con0) != mode)
                modes = 2;
        }
        if (wide && (bus.reg == 0x102 || cpu && cpu->reg == 0x102) && h > 0x28 && h < 0xe0) broken = true;
        // For windows that open left of the picture it decides when the line begins.
        if (h >= 0x10 && h <= 0x26 && (bus.reg == 0x8e || (n && writes[n - 1].reg == 0x8e && writes[n - 1].at + 1 >= t))) early = v;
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

        if (h == 0x12 && clx) seen = rr_lisa_collisions(lisa);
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
        if (aside || line == early) {
            if (v > top && v < bottom) (aside ? modes_twice : window_early)++;
            continue;
        }
        if (!comparable) continue;
        const u32 *p = (const u32 *)o.amiga->denise.pixelEngine.workingPtr(line);
        const int long_line = length_of[line & 1];
        auto mine = [&](int c) { return c + SHIFT < long_line ? row[line & 1][c + SHIFT] : row[v & 1][c + SHIFT - long_line]; };
        int first = 0, bad = 0;
        for (int c = FIRST; c < END; c++, pixels++)
            if (!same(o, p[c], mine(c)) && !bad++) first = c;
        if (bad && first >= WRAPPED)
            past_the_end++; // sprites there, which the reference never draws
        else if (bad) {
            snprintf(why, sizeof why, "line %x column %d: %d pixels", line, first, bad);
            if (getenv("V")) {
                printf("%s\nheard ", why);
                for (auto &w : heard)
                    printf("%s", w.c_str());
                puts("");
                for (int c = first - 4 < FIRST ? FIRST : first - 4, k = 0; k < 400 && c < END; k++, c++)
printf("  %d: vA %06x [%s] ours %06x [%s]%s\n", c, colour_behind(p[c], mine(c)), number_of(p[c]).c_str(), mine(c), number_of(texel_of(o, mine(c))).c_str(), same(o, p[c], mine(c)) ? "" : " *");
            }
            return why;
        }
    }
    return "";
}
#include "aga_lisa_scenes.h"

int main(int argc, char **argv) {
    const int kind = argc > 1 ? atoi(argv[1]) : 0;
    const uint64_t count = argc > 2 ? strtoull(argv[2], 0, 10) : 50, first = argc > 3 ? strtoull(argv[3], 0, 10) : 0;
    clx = argc > 4 && !strcmp(argv[4], "collisions");
    fault = argc > 4 && !strcmp(argv[4], "fault"); // our side gets a wrong scroll, to see that the check notices
    o.ntsc = kind >= 10; // kinds 10 to 15: the same at 60 Hz
    o.start();
    o.restart();
    agnus = (RrAgnus *)calloc(1, rr_agnus_size());
    lisa = (RrLisa *)calloc(1, rr_lisa_size());
    uint64_t differ = 0;
    for (uint64_t i = first; i < first + count; i++) {
        Rnd r{(i + 1) * 0x9e3779b97f4a7c15ull + kind};
        for (int k = 0; k < 4; k++)
            r();
        o.restart();
        for (Opt x : {Opt::DENISE_CLX_SPR_SPR, Opt::DENISE_CLX_SPR_PLF, Opt::DENISE_CLX_PLF_PLF})
            if (clx) o.emu.set(x, 1);
        rr_alice_init(agnus, (uint16_t)o.agnus->pos.v, (uint16_t)o.agnus->pos.h);
        if (o.ntsc) rr_agnus_write(agnus, 0x1dc, 0);
        rr_lisa_init(lisa);
        rr_lisa_habits(lisa, getenv("HABITS") ? atoi(getenv("HABITS")) : 0xff);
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
