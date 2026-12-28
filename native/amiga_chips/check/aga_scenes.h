// Random scenes for Alice. Kind 0: bitplanes, steady. 1: and sprites. 2: a Copper list of waits, skips and colours. 3: Copper writes to the display
// registers. 4: and blits. 5: register writes by the CPU at any clock.
static void put(uint32_t at, uint16_t v) {
    ram[at & (RAM - 2)] = v >> 8;
    ram[(at & (RAM - 2)) + 1] = (u8)v;
}
static bool doubled; // FMODE's scan doubling: vAmiga does not do it in super high resolution, so that is left out
static uint16_t con0(Rnd &r) {
    if (r(3)) return (uint16_t)((r(4) == 0 ? 0x8000 : r(6) == 0 && !doubled ? 0x40 : 0) | (r(3) ? 0x10 : r(8) << 12) | 0x201);
    const int k = r(8);
    return (uint16_t)(k < 4 ? r(7) << 12 : k < 7 ? 0x8000 | r(5) << 12 : (r(16) << 12)) | 0x200;
}
// Left out: a new resolution in mid-scene with wide fetches (FMODE's low bits). Where the fetch units pick up again in the very line of the change,
// vAmiga and ours differ, and no document says which is right. RESMIX=1 puts it back.
static bool wide;
static uint16_t first_con0;
static uint16_t con0_later(Rnd &r) {
    const uint16_t v = con0(r);
    return wide && !getenv("RESMIX") ? (v & ~0x8040) | (first_con0 & 0x8040) : v;
}
static bool sane; // DDFSTRT from $18 and before DDFSTOP
static uint16_t ddf(Rnd &r, bool stop) {
    if (sane) return (uint16_t)((stop ? 0xa0 + r(0x40) : 0x18 + r(0x80)) & 0xfe);
    const int k = r(4);
    return (uint16_t)(k ? (stop ? 0xa0 + r(0x40) : 0x18 + r(0x40)) & 0xfe : (stop ? 0x18 + r(0xcc) : r(0xd8)) & 0xfe);
}
static std::vector<Write> scene(int kind, Rnd &r, uint64_t &length, std::string &note) {
    sane = kind >= 3;
    doubled = r(4) == 0;
    std::vector<Write> w;
    uint64_t t = 1;
    char s[200];
    auto add = [&](int reg, int v) {
        w.push_back({t, (uint16_t)reg, (uint16_t)v});
        t += 4;
        snprintf(s, sizeof s, "%03x=%04x ", reg, v & 0xffff);
        if (!(reg >= 0xe0 && reg < 0x100) && !(reg >= 0x120 && reg < 0x140)) note += s;
    };
    for (auto &b : ram)
        b = (u8)r();
    const int vs = 20 + r(60);
    add(0x08e, vs << 8 | 0x81);
    add(0x090, ((vs + 20 + r(150)) & 0xff) << 8 | 0xc1);
    uint16_t a = ddf(r, false), b = ddf(r, true);
    add(0x092, a);
    add(0x094, b);
    add(0x100, first_con0 = con0(r));
    add(0x108, (int)(r(200) * 2) - 200);
    add(0x10a, (int)(r(200) * 2) - 200);
    for (int p = 0; p < 8; p++) {
        const uint32_t x = r() & (RAM - 2);
        add(0xe0 + p * 4, x >> 16);
        add(0xe2 + p * 4, x & 0xffff);
    }
    const int fm = doubled || r(4) ? r(16) | (doubled ? 0x4000 : 0) | (r(4) == 0 ? 0x8000 : 0) : 0, sw = fm >> 2 & 3 ? (fm >> 2 & 3) == 3 ? 4 : 2 : 1;
    add(0x1fc, fm);
    wide = fm & 3;
    int dma = 0x8300;
    if (kind >= 1) {
        dma |= 0x20;
        for (int n = 0; n < 8; n++) {
            uint32_t x = 0x60000 + n * 0x1800;
            add(0x120 + n * 4, x >> 16);
            add(0x122 + n * 4, x & 0xffff);
            int v = 26 + r(30);
            for (int k = 0; k < 4; k++) {
                const int e = v + (r(6) ? 1 + r(40) : 0);
                put(x, (v & 0xff) << 8 | r(256));
                put(x + 2 * sw, (e & 0xff) << 8 | (v >> 8) << 2 | (e >> 8) << 1 | (r(256) & (r(8) ? 0x99 : 0xf9)));
                x += (4 + (e - v) * 4) * sw;
                v = e + r(20) + (r(3) ? 1 : 0);
            }
            put(x, 0);
            put(x + 2 * sw, 0);
        }
    }
    if (kind >= 2) { // a Copper list, the beam's order mostly kept
        uint32_t x = 0x80000;
        dma |= 0x80;
        if (kind >= 4) {
            dma |= 0x40 | (r(2) << 10);
            add(0x2e, 2);
        }
        add(0x80, 8);
        add(0x82, 0);
        add(0x84, 8);
        add(0x86, 0x4000);
        for (int list = 0; list < 2; list++) {
            x = 0x80000 + list * 0x4000;
            int v = r(40);
            const int n = 30 + r(120);
            for (int k = 0; k < n; k++) {
                const int what = r(20);
                if (x > 0x83e00 + list * 0x4000) break;
                if (kind >= 4 && r(6) == 0) { // wait for the Blitter, set it up, start it
                    auto m = [&](int reg, int val) {
                        put(x, reg);
                        put(x + 2, (uint16_t)val);
                        x += 4;
                    };
                    auto p = [&](int reg, uint32_t at) {
                        m(reg, at >> 16);
                        m(reg + 2, at & 0xfffe);
                    };
                    m(0x0001 | (r(3) ? 0 : (v & 0xff) << 8), 0x0000 | (r(3) ? 0 : 0x7f00));
                    const int mode = r(3), line = mode == 2, chan = r(mode == 1 ? 15 : 16), w = line ? 2 : 1 + r(20),
                              lines = 1 + r(40); // mode 0 copy, 1 fill, 2 line
                    const uint32_t d = 0x20000 + (r() & 0x1fffe);
                    auto mod = [&] { return (int)r(40) * 2; };
                    if (line) {
                        m(0x40, r(16) << 12 | 0xb00 | (r(3) ? 0xca : 0x4a));
                        m(0x42, r(16) << 12 | r(8) << 2 | (r(2) << 6) | 1);
                        m(0x44, 0xffff);
                        m(0x46, 0xffff);
                        p(0x48, d);
                        p(0x54, d);
                        m(0x52, -(int)(r(100) * 2));
                        m(0x60, 40);
                        m(0x66, 40);
                        m(0x62, r(60) * 4);
                        m(0x64, -(int)(r(60) * 4));
                        m(0x72, r(2) ? 0xffff : r());
                        m(0x74, 0x8000);
                    } else {
                        const int desc = r(2) || mode == 1;
                        m(0x40, r(16) << 12 | chan << 8 | (r(2) ? 0xca : r(256)));
                        m(0x42, r(16) << 12 | (mode == 1 ? (8 << r(2)) | r(2) << 2 : 0) | desc << 1);
                        if (r(2)) {
                            m(0x44, r());
                            m(0x46, r());
                        }
                        for (int c = 0; c < 3; c++)
                            p(0x48 + c * 4, 0x20000 + (r() & 0x3fffe));
                        p(0x54, d);
                        for (int c = 0; c < 4; c++)
                            m(0x60 + c * 2, mod());
                        if (r(3) == 0) {
                            m(0x70, r());
                            m(0x72, r());
                            m(0x74, r());
                        }
                    }
                    m(0x58, lines << 6 | w);
                    continue;
                }
                if (kind >= 3 && kind != 5 && what < 9 && v > 25 && r(4)) { // one display register
                    const int only = getenv("ONLY") ? atoi(getenv("ONLY")) : -1;
                    const int g = only >= 0 ? only : r(10);
                    int reg = 0x180, val = r() & 0xffff;
                    if (g == 0)
                        reg = 0x100, val = con0_later(r);
                    else if (g == 1)
                        reg = 0x108 + 2 * r(2), val = (int)r(200) * 2 - 200;
                    else if (g <= 3) {
                        const int p = r(16);
                        reg = 0xe0 + p * 2;
                        val = p & 1 ? val : r(32);
                    } else if (g == 4)
                        reg = 0x096, val = (r(2) ? 0x8000 : 0) | (r(3) ? 0x100 : 0x20);
                    else if (g == 5)
                        reg = 0x92, val = ddf(r, false);
                    else if (g == 6)
                        reg = 0x94, val = ddf(r, true);
                    else if (g == 7) {
                        const int p = r(16);
                        reg = 0x120 + p * 2;
                        val = p & 1 ? val : r(32);
                    } else if (g == 8)
                        reg = r(2) ? 0x8e : 0x90, val = (r(2) ? (v + r(4)) & 0xff : r(256)) << 8 | 0x81;
                    else if (g == 9)
                        reg = 0x140 + 8 * r(8) + 2 * r(2), val = ((v + r(20)) & 0xff) << 8 | (r(256) & 0x81);
                    put(x, reg);
                    put(x + 2, (uint16_t)val);
                } else if (what < 9) {
                    put(x, 0x180 + r(32) * 2);
                    put(x + 2, (u16)r());
                } else if (what < 18) {
                    v += r(4) ? r(3) : r(12);
                    const int h = r(0x71) * 2;
                    put(x, (v & 0xff) << 8 | h | 1);
                    put(x + 2, (r(4) ? 0xfffe : 0x8000 | (r() & 0x7ffe)) | (what == 17));
                } else if (what == 18) {
                    put(x, 0x1fe);
                    put(x + 2, 0);
                } else if (r(what == 19 && k && ram[(x - 4) + 1] & 1 ? 1 : 4) == 0) {
                    put(x, r(2) ? 0x88 : 0x8a);
                    put(x + 2, 0);
                } else {
                    put(x, 0x1a0);
                    put(x + 2, 0);
                }
                x += 4;
            }
            put(x, 0xffff);
            put(x + 2, 0xfffe);
        }
    }
    if (r(10) == 0) dma &= ~0x100;
    add(0x096, dma);
    if (kind >= 2 && r(2)) {
        t += r(60000);
        add(r(3) ? 0x88 : 0x8a, 0);
    }
    if (kind == 5) { // the CPU writes to the display registers, at any clock, also while the Copper list runs
        t = 227 * 30;
        const int only = getenv("ONLY") ? atoi(getenv("ONLY")) : -1;
        const int n = 40 + r(200);
        for (int k = 0; k < n; k++) {
            const uint64_t gap = 2 + r(r(4) ? 60 : 900);
            t += gap == 3 ? 4 : gap; // a 68000 writes two clocks apart (long words: pointers, sprites), or four and more
            const int g = only >= 0 ? only : r(12);
            if (g == 0)
                t += 6;
            else if (gap == 2 && !(g == 2 || g == 3 || g == 7 || g == 9))
                t += 2;
            int reg = 0x180, val = r() & 0xffff;
            if (g == 0)
                reg = 0x100, val = con0_later(r);
            else if (g == 1)
                reg = 0x108 + 2 * r(2), val = (int)r(200) * 2 - 200;
            else if (g <= 3) {
                const int p = r(16);
                reg = 0xe0 + p * 2;
                val = p & 1 ? val : r(32);
            } else if (g == 4)
                reg = 0x096, val = (r(2) ? 0x8000 : 0) | (r(3) ? 0x100 : 0x20);
            else if (g == 5)
                reg = 0x92, val = ddf(r, false);
            else if (g == 6)
                reg = 0x94, val = ddf(r, true);
            else if (g == 7) {
                const int p = r(16);
                reg = 0x120 + p * 2;
                val = p & 1 ? val : r(32);
            } else if (g == 8)
                reg = r(2) ? 0x8e : 0x90, val = (r(2) ? (t / 227 + r(4)) & 0xff : r(256)) << 8 | 0x81;
            else if (g == 9)
                reg = 0x140 + 8 * r(8) + 2 * r(2), val = ((t / 227 + r(20)) & 0xff) << 8 | (r(256) & 0x81);
            else if (g == 10)
                reg = r(3) ? 0x88 : 0x8a;
            else if (g == 11)
                reg = 0x96, val = (r(3) ? 0x8000 : 0) | (r(2) ? 0x80 : 0x40);
            w.push_back({t, (uint16_t)reg, (uint16_t)val});
        }
    }
    length = 227 * 313 + 227 * 60;
    return w;
}
