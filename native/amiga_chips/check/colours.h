// What vAmiga's picture holds for each of the 4,096 colours, and where its pixels are (MIT, ours). vAmiga is only driven and observed.
#pragma once
#include "oracle.h"
using namespace vamiga;
static u64 texel[4096], half[4096]; // what vAmiga's monitor makes of a colour, and of the same at half strength

static u64 texel_of(u16 colour) { return colour & 0x8000 ? half[colour & 0xfff] : texel[colour]; }

// Draws each of the 4,096 colours with vAmiga, full and half-brite, and notes what comes out.
static void calibrate(Oracle &o) {
    Agnus &a = *o.agnus;
    auto poke = [&](int reg, int value) {
        o.poke(reg, value);
        for (int i = 0; i < 4; i++)
            o.clock();
    };
    poke(0x8e, 0x1c81), poke(0x90, 0xfcc1), poke(0x92, 0x38), poke(0x94, 0xd0);
    memset(o.ram() + 0x10000, 0xff, 0x10000);
    poke(0xf4, 1), poke(0x96, 0x8300);
    for (int pass = 0; pass < 2; pass++) {
        while (a.pos.v != 1)
            o.clock();
        poke(0x100, pass ? 0x6200 : 0x200);
        int next = 0, done[313][32];
        memset(done, -1, sizeof done);
        for (int seen = 0; seen < 4096;) {
            const int v = (int)a.pos.v, h = (int)a.pos.h;
            if (v == 1 && h == 9) o.poke(0xf4, 1);
            if (v == 1 && h == 15) o.poke(0xf6, 0);
            if (v > 40 && v < 230 && h >= 0x50 && h < 0xd0 && !(h & 3) && next < 4096) {
                o.poke(0x180, (u16)next);
                done[v][(h - 0x50) / 4] = next++;
            }
            o.clock();
            if (a.pos.h != 0x30 || a.pos.v <= 40) continue;
            const int line = (int)a.pos.v - 1;
            for (int k = 0; k < 32; k++) {
                if (done[line][k] < 0) continue;
                (pass ? half : texel)[done[line][k]] = o.amiga->denise.pixelEngine.workingPtr(line)[4 * (0x50 + 4 * k - 18) + 6];
                done[line][k] = -1;
                seen++;
            }
        }
    }
}

// Column c of vAmiga's line is our pixel c + 72 counted from the line's first colour clock. The last ones belong to the next line's clocks.
constexpr int SHIFT = 72, FIRST = 69, END = 907, LINE = 908;
// From here on Denise's counter has started again.
constexpr int WRAPPED = 836;
