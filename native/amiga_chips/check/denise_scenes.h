// Random screens. Kind 0: one playfield, steady. 1: every mode (dual playfield, hold and modify, half-brite) and priority. 2: and sprites.
// 3: and a Copper list that writes colours. 4: Copper writes to every register of Denise. 5: the CPU's, at any clock.
static void put(uint32_t at, uint16_t v) {
    ram[at & (RAM - 2)] = v >> 8;
    ram[(at & (RAM - 2)) + 1] = (u8)v;
}
static uint16_t rgb(Rnd &r) { return (uint16_t)((4 + r(12)) << 8 | (4 + r(12)) << 4 | (4 + r(12))); }
static uint16_t con0(Rnd &r, int kind) {
    if (ecs && r(3) == 0) return (uint16_t)(r(3) << 12 | 0x240 | r(2) | (kind && r(4) == 0 ? 0x400 : 0)); // super high resolution
    const bool hi = r(3) == 0;
    uint16_t v = (uint16_t)((hi ? 0x8000 | r(5) << 12 : r(7) << 12) | 0x200);
    if (kind >= 1) {
        const int k = r(4);
        if (k == 1) v |= 0x400;
        if (k == 2) v |= 0x800;
    }
    return ecs ? v | r(2) : v;
}
static uint16_t con2(Rnd &r) { return (uint16_t)(r(5) | r(5) << 3 | r(2) << 6 | (ecs && r(8) == 0 ? 0x200 : 0)); }
static uint16_t con3(Rnd &r) { return (uint16_t)(r(2) << 5 | (r(4) ? 0 : 0x10)); }
static uint16_t high_bits(Rnd &r) { return (uint16_t)((r(3) ? 0x2000 : 0) | (r(4) ? 0 : 0x20) | (r(3) ? 0x100 : 0)); }
static uint16_t con1(Rnd &r) {
    const int k = r(4);
    return (uint16_t)(k == 0 ? 0 : k == 1 ? r(16) * 0x11 : r(256));
}
static std::vector<Write> scene(int kind, Rnd &r, uint64_t &length, std::string &note) {
    std::vector<Write> w;
    uint64_t t = 1;
    char s[200];
    auto add = [&](int reg, int v) {
        w.push_back({t, (uint16_t)reg, (uint16_t)v});
        t += 4;
        snprintf(s, sizeof s, "%03x=%04x ", reg, v & 0xffff);
        if (!(reg >= 0xe0 && reg < 0xf8) && !(reg >= 0x120 && reg < 0x140) && reg < 0x180) note += s;
    };
    for (auto &b : ram)
        b = (u8)r();
    for (int i = 0; i < 32; i++)
        add(0x180 + 2 * i, rgb(r));
    const int vs = 28 + r(60), wide = r(3);
    add(0x08e, vs << 8 | (wide ? 0x81 : 2 + r(0xfe)));
    add(0x090, ((vs + 20 + r(150)) & 0xff) << 8 | (wide ? 0xc1 : r(0xc8)));
    if (ecs) add(0x106, con3(r));
    if (ecs && r(2)) add(0x1e4, high_bits(r));
    const uint16_t c0 = con0(r, kind);
    const int start = (r(3) ? 0x38 : 0x18 + 4 * r(0x18)) + (c0 & 0x8000 && r(2) ? 4 : 0);
    add(0x092, start);
    add(0x094, start + 8 * (1 + r((0xd8 - start) / 8)));
    add(0x100, c0);
    add(0x102, con1(r));
    {
        const int c2 = kind ? con2(r) : 0;
        add(0x104, clx ? 0x24 | (c2 & 0x40) : c2);
    }
    add(0x108, (int)(r(200) * 2) - 200);
    add(0x10a, (int)(r(200) * 2) - 200);
    for (int p = 0; p < 6; p++) {
        const uint32_t x = r() & (RAM - 2);
        add(0xe0 + p * 4, x >> 16);
        add(0xe2 + p * 4, x & 0xffff);
    }
    if (clx) {
        Rnd q{r.s ^ 0x5555};
        q();
        add(0x98, (q() & (q(3) ? q() : 0xffff)) & 0xffff);
    }
    int dma = 0x8300;
    if (kind >= 2) {
        dma |= 0x20;
        const int base = 0x40 + r(100), att = r(2);
        for (int n = 0; n < 8; n++) {
            uint32_t x = 0x60000 + n * 0x1000;
            add(0x120 + n * 4, x >> 16);
            add(0x122 + n * 4, x & 0xffff);
            int v = 26 + r(30);
            for (int k = 0; k < 4; k++) {
                const int e = v + (r(6) ? 1 + r(40) : 0);
                put(x, (v & 0xff) << 8 | ((base + r(20)) & 0xff));
                put(x + 2, (e & 0xff) << 8 | (v >> 8) << 2 | (e >> 8) << 1 | r(2) | (att && r(4) && !clx ? 0x80 : 0) | (ecs ? r(2) << 4 : 0));
                x += 4 + (e - v) * 4;
                v = e + r(20) + (r(3) ? 1 : 0);
            }
            put(x, 0);
            put(x + 2, 0);
        }
    }
    auto any = [&](int &reg, int &val, int line) {
        const int g = kind == 3 ? 0 : r(ecs ? 10 : 8);
        if (g <= 1)
            reg = 0x180 + 2 * r(32), val = rgb(r);
        else if (g == 2)
            reg = 0x100, val = con0(r, kind);
        else if (g == 3)
            reg = 0x102, val = con1(r);
        else if (g == 4)
            reg = 0x104, val = con2(r);
        else if (g == 5)
            reg = r(2) ? 0x8e : 0x90, val = ((reg == 0x8e ? vs : 0xf0) & 0xff) << 8 | r(256);
        else if (g == 6)
            reg = 0x144 + 8 * r(8) + 2 * r(2), val = r();
        else if (g == 8)
            reg = 0x106, val = con3(r);
        else if (g == 9)
            reg = 0x1e4, val = high_bits(r);
        else
            reg = 0x140 + 8 * r(8) + 2 * r(2), val = (line & 0xff) << 8 | (reg & 2 ? r(256) & (ecs ? 0x91 : 0x81) : 0x40 + r(120));
    };
    if (kind >= 3 && kind != 5) {
        uint32_t x = 0x70000;
        dma |= 0x80;
        add(0x80, 7);
        add(0x82, 0);
        add(0x84, 7);
        add(0x86, 0);
        int v = 27;
        for (int k = 0; k < 400 && v < 300; k++) {
            if (r(2)) {
                v += r(3);
                const int h = r(0x71) * 2;
                if (v > 255) {
                    break;
                }
                put(x, v << 8 | h | 1);
                put(x + 2, 0xfffe);
            } else {
                int reg, val;
                any(reg, val, v);
                put(x, reg);
                put(x + 2, (uint16_t)val);
            }
            x += 4;
        }
        put(x, 0xffff);
        put(x + 2, 0xfffe);
    }
    add(0x096, dma);
    if (kind == 5) {
        t = 227 * 30;
        const int n = 40 + r(300);
        for (int k = 0; k < n; k++) {
            t += 4 + r(r(4) ? 60 : 900);
            int reg, val;
            any(reg, val, (int)(t / 227));
            w.push_back({t, (uint16_t)reg, (uint16_t)val});
        }
    }
    length = 227 * 313 + 227 * 60;
    return w;
}
