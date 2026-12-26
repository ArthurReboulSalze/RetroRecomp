// Random scenes for Paula. Kind 0: DMA on steady settings, as a music player starts it. 1: and new samples, volumes and periods while they
// play. 2: words written by the CPU, without DMA. 3: channels that shape the next one. 4: anything at any clock. 5: and a Copper list, blits and a
// screen of bitplanes.
static std::vector<Write> scene(int kind, Rnd &r, uint64_t &length) {
    std::vector<Write> w;
    uint64_t t = 1;
    auto add = [&](int reg, int v) {
        w.push_back({t, (uint16_t)reg, (uint16_t)v});
        t += 4;
    };
    for (auto &b : ram)
        b = (u8)r();
    auto period = [&] { return kind == 4 && !r(12) ? (int)r(124) : r(4) ? 124 + (int)r(400) : 124 + (int)r(3000); };
    auto words = [&] { return r(4) ? 1 + (int)r(12) : 1 + (int)r(200); };
    auto where = [&](int c) {
        const uint32_t x = r() & (RAM - 2);
        add(0xa0 + c * 16, x >> 16);
        add(0xa2 + c * 16, x & 0xffff);
    };
    auto volume = [&] { return r(6) ? (int)r(65) : (int)r() & 0xffff; };
    for (int c = 0; c < 4; c++) {
        where(c);
        add(0xa4 + c * 16, words());
        add(0xa6 + c * 16, period());
        add(0xa8 + c * 16, volume());
    }
    add(0x9a, 0xc000 | (r(3) ? 0x0780 : r() & 0x3fff));
    if (kind >= 3) add(0x9e, 0x8000 | (r() & 0xff));
    if (kind != 2) add(0x96, 0x8200 | (1 + r(15)));
    length = 227 * 200;
    if (kind == 0) return w;
    if (kind == 5) {
        uint32_t x = 0x70000;
        auto put = [&](int v) {
            ram[x] = (u8)(v >> 8);
            ram[x + 1] = (u8)v;
            x += 2;
        };
        for (int k = 0, v = 0; k < 60; k++) {
            v += r(4);
            put((v & 0xff) << 8 | r(0x71) * 2 | 1);
            put(0xfffe);
            const int g = r(8), c = r(4) * 16;
            put(g < 2 ? 0x9c : g == 2 ? 0x9a : g == 3 ? 0x96 : g == 4 ? 0xa8 + c : g == 5 ? 0xa6 + c : g == 6 ? 0xa4 + c : 0xaa + c);
            put(g < 2 ? (r(2) ? 0x8000 : 0) | (r() & 0x3fff) : g == 2 ? (r(3) ? 0xc000 : 0) | (r() & 0x3fff) : g == 3 ? (r(2) ? 0x8000 : 0) | (r() & 15)
                : g == 5 ? period() : g == 6 ? words() : r() & 0x7f);
        }
        put(0xffff);
        put(0xfffe);
        add(0x2e, 2);
        add(0x80, 7);
        add(0x82, 0);
        add(0x88, 0);
        add(0x96, 0x82c0);
        if (r(2)) { // a screen, sometimes as wide as it can be
            add(0x8e, 0x2c81);
            add(0x90, 0x2cc1);
            add(0x92, r(3) ? 0x38 : 0x18);
            add(0x94, r(3) ? 0xd0 : 0xd8);
            add(0x100, r(2) ? r(7) << 12 | 0x200 : 0x8200 | r(5) << 12);
            add(0x96, 0x8100);
        }
        for (int k = 0; k < 6; k++) {
            add(0x40, 0x09f0);
            add(0x44, 0xffff);
            add(0x46, 0xffff);
            add(0x54, 1);
            add(0x56, 0);
            add(0x58, (1 + r(20)) << 6 | (1 + r(20)));
            t += 3000;
        }
        length = 227 * 330;
    }
    const int n = 40 + r(150);
    for (int k = 0; k < n; k++) {
        t += 4 + r(r(3) ? 100 : 1500);
        const int c = r(4), at = c * 16, g = r(12);
        if (kind == 2) {
            if (g < 8) add(0xaa + at, r());
            else if (g == 8) add(0xa8 + at, volume());
            else if (g == 9) add(0xa6 + at, period());
            else add(0x9c, 0x80 << c);
            continue;
        }
        switch (g) {
        case 0: where(c); break;
        case 1: add(0xa4 + at, words()); break;
        case 2: case 3: add(0xa6 + at, period()); break;
        case 4: case 5: add(0xa8 + at, volume()); break;
        case 6: case 7: add(0x9c, r(4) ? 0x0780 : 0x80 << c); break;
        case 8: case 9: add(0x96, (r(2) ? 0x8000 : 0) | (r(8) ? 1 << c : r(16) | (r(2) ? 0x200 : 0))); break;
        case 10: if (kind >= 3) add(0x9e, (r(2) ? 0x8000 : 0) | 1 << r(8)); break;
        default:
            if (kind >= 4) {
                const int m = r(4);
                if (m == 0) add(0xaa + at, r());
                else if (m == 1) add(0x9a, (r(3) ? 0x8000 : 0) | (r() & 0x7fff));
                else if (m == 2) add(0x9c, (r(2) ? 0x8000 : 0) | (r() & 0x3fff));
                else add(0xa4 + at, r(3));
            }
        }
    }
    if (t > length) length = t;
    return w;
}
