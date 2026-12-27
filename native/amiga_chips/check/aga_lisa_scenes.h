// Random screens. Kind 0: one playfield, steady. 1: every mode (dual playfield, hold and modify, half-brite) and priority. 2: and sprites.
// 3: and a Copper list that writes colours. 4: Copper writes to every register of Denise. 5: the CPU's, at any clock.
static void put(uint32_t at, uint16_t v) {
    ram[at & (RAM - 2)] = v >> 8;
    ram[(at & (RAM - 2)) + 1] = (u8)v;
}
static uint16_t rgb(Rnd &r) { return (uint16_t)r(0x1000); }
// FULL (environment, bits): 1 the new modes and planes, 2 BPLCON3's sprite and border bits, 4 BPLCON4, 8 FMODE, 16 fine scroll and window, 64 fine sprites, 32 super high
// resolution. All by default.
static int full() {
    static const int f = getenv("FULL") ? atoi(getenv("FULL")) : 127;
    return f;
}
static int sprite_words;
static uint16_t first_con0;
static uint16_t con0(Rnd &r, int kind) {
    int res = r(3) == 0 ? 0x8000 : full() & 32 && r(5) == 0 ? 0x40 : 0;
    if (wide) res = first_con0 & 0x8040; // see aga_scenes.h
    int planes = full() & 1 && r(2) ? r(9) : res ? r(5) : r(7);
    uint16_t v = (uint16_t)(res | (planes & 7) << 12 | (planes & 8) << 1 | 0x200 | r(2));
    if (kind >= 1) {
        const int k = r(4);
        if (k == 1) v |= 0x400;
        if (k == 2) v |= 0x800;
    }
    return v;
}
static uint16_t con2(Rnd &r) { return (uint16_t)(r(5) | r(5) << 3 | r(2) << 6 | (full() & 1 && r(4) == 0 ? 0x200 : 0)); }
static uint16_t con1(Rnd &r) {
    const int k = r(4);
    return (uint16_t)((k == 0 ? 0 : k == 1 ? r(16) * 0x11 : r(256)) | (full() & 16 && r(2) ? r(256) << 8 : 0));
}
static uint16_t con3(Rnd &r) { return (uint16_t)((full() & 1 && r(2) ? r(8) : 3) << 10 | (full() & 2 ? r(4) << 6 | (r(3) ? 0 : r(2) << 5 | (getenv("BORDER") ? r(2) << 1 : 0)) : 0)); }
static uint16_t con4(Rnd &r) { return full() & 4 && r(2) ? (uint16_t)r() : 0x11; }
static std::vector<Write> scene(int kind, Rnd &r, uint64_t &length, std::string &note) {
    std::vector<Write> w;
    uint64_t t = 1;
    char s[200];
    auto add = [&](int reg, int v) {
        w.push_back({t, (uint16_t)reg, (uint16_t)v});
        t += 4;
        snprintf(s, sizeof s, "%03x=%04x ", reg, v & 0xffff);
        if (!(reg >= 0xe0 && reg < 0x100) && !(reg >= 0x120 && reg < 0x140) && (reg < 0x180 || reg == 0x1fc)) note += s;
    };
    if (kind == 9) { // one sprite, 64 wide, its words other in every line; START: where it begins, near its DMA
        const int start = (int)strtol(getenv("START"), 0, 0), n = getenv("SPRITE") ? atoi(getenv("SPRITE")) : 0, fm = getenv("FM") ? atoi(getenv("FM")) : 12;
        for (auto &b : ram) b = 0;
        const uint32_t size = fm == 12 ? 16 : fm ? 8 : 4;
        uint32_t at = 0x10000;
        put(at, 0x3000 | (start >> 3 & 255)), put(at + size / 2, 0xf000 | (start >> 2 & 1) | (start & 3) << 3);
        for (int l = 0; l < 190; l++) for (uint32_t k = 0; k < size / 2; k += 2) put(at + size * (l + 1) + k, l & 1 ? 0xffff : 0), put(at + size * (l + 1) + size / 2 + k, l & 2 ? 0xffff : 0);
        add(0x106, 0xc00), add(0x10c, 0x11), add(0x1fc, fm), add(0x100, 0x1200), add(0x092, 0x38), add(0x094, 0xd0), add(0x0e0, 4), add(0x0e2, 0), add(0x108, 0xffd8), add(0x08e, 0x2c30), add(0x090, 0x2cc1);
        for (int i = 0; i < 32; i++) add(0x180 + 2 * i, i * 0x123 & 0xfff);
        for (int k = 0; k < 8; k++) add(0x120 + 4 * k, k == n ? 1 : 0), add(0x122 + 4 * k, k == n ? 0 : 0x8000);
        add(0x096, 0x8320);
        length = 313 * 227 * 2;
        return w;
    }
    for (auto &b : ram)
        b = (u8)r();
    wide = 0;
    for (int half = 0; half < 2; half++)
        for (int bank = 0; bank < 8; bank++) {
            add(0x106, bank << 13 | half << 9 | 0xc00);
            for (int i = 0; i < 32; i++)
                add(0x180 + 2 * i, rgb(r));
        }
    const uint16_t c3 = kind ? con3(r) : 0xc00, c4 = kind ? con4(r) : 0x11;
    add(0x106, c3);
    add(0x10c, c4);
    const int fm = full() & 8 && r(2) ? r(16) : 0;
    sprite_words = fm >> 2 == 3 ? 4 : fm >> 2 ? 2 : 1;
    add(0x1fc, fm);
    const int vs = 28 + r(60), plain = r(3);
    add(0x08e, vs << 8 | (plain ? 0x81 : 2 + r(0xfe)));
    add(0x090, ((vs + 20 + r(150)) & 0xff) << 8 | (plain ? 0xc1 : r(0xc8)));
    const uint16_t c0 = first_con0 = con0(r, kind);
    wide = fm & 3;
    const int start = (r(3) ? 0x38 : 0x18 + 4 * r(0x18)) + (c0 & 0x8000 && r(2) ? 4 : 0);
    if (full() & 16 && r(3) == 0) add(0x1e4, 0x2000 | ((vs + 20) & 0) | (r() & 0x1818));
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
    for (int p = 0; p < 8; p++) {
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
            uint32_t x = 0x60000 + n * 0x2000 + (sprite_words > 1 ? r(4) * 2 : 0);
            add(0x120 + n * 4, x >> 16);
            add(0x122 + n * 4, x & 0xffff);
            int v = 26 + r(30);
            for (int k = 0; k < 4; k++) {
                const int e = v + (r(6) ? 1 + r(40) : 0);
                put(x, (v & 0xff) << 8 | ((base + r(20)) & 0xff));
                put(x + 2 * sprite_words, (e & 0xff) << 8 | (v >> 8) << 2 | (e >> 8) << 1 | r(2) | (full() & 64 && r(2) ? r(4) << 3 : 0) | (att && r(4) && !clx ? 0x80 : 0));
                x += (4 + (e - v) * 4) * sprite_words;
                v = e + r(20) + (r(3) ? 1 : 0);
            }
            put(x, 0);
            put(x + 2 * sprite_words, 0);
        }
    }
    auto any = [&](int &reg, int &val, int line) {
        const int g = kind == 3 ? 0 : r(10);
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
        else if (g == 8)
            reg = 0x106, val = con3(r) | (r(2) ? r(8) << 13 : 0) | (r(3) ? 0 : 0x200);
        else if (g == 9)
            reg = 0x10c, val = con4(r);
        else if (g == 6 && sprite_words > 1) // vAmiga keeps the other words of a wide sprite; Amiberry and we do not
            reg = 0x180, val = rgb(r);
        else if (g == 6)
            reg = 0x144 + 8 * r(8) + 2 * r(2), val = r();
        else
            reg = 0x140 + 8 * r(8) + 2 * r(2), val = (line & 0xff) << 8 | (reg & 2 ? r(256) & 0x81 : 0x40 + r(120));
    };
    if (kind >= 3 && kind != 5) {
        uint32_t x = 0x80000;
        dma |= 0x80;
        add(0x80, 8);
        add(0x82, 0);
        add(0x84, 8);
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
