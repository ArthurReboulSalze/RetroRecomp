// Lisa (AGA, the Amiga 1200's Denise): the words Alice fetches and the colours become pixels.
//
// Original code (MIT), written from the published hardware description (wide parallel to serial converters, extended scroll and sprite
// positions, the 256 colours of 24 bits and their banks, HAM8, the sprite resolutions) and settled by observing vAmiga's and
// Amiberry's Lisa from outside (register writes and fetched words in, pixels out).
//
// `run` draws colour clocks, eight super high resolution pixels each. It listens to the chips' register bus, like the chip: the words on it
// are its `Word`s.
#pragma once
#include "bus.h"

#include <cstdint>

namespace rr_chips {

class Lisa {
public:
    // Super high resolution pixels of a colour clock.
    static constexpr int PIXELS = 8;
    // For the check against vAmiga only, zero otherwise: where its Lisa and Amiberry's differ, do as vAmiga.
    enum Habit : uint8_t {
        SHORT_HAM6 = 1,         // a HAM6 component gets zeros below its four bits (Amiberry, and we: the same four bits again)
        HAM_BITS = 2,           // under HAM, BPLCON4 changes the bits that modify and not the control bits
        CLEAR_IS_0 = 4,         // in dual playfield a clear pixel is colour 0 whatever BPLCON4 says
        HALVES_ALL = 8,         // half-brite: colours 32 to 63 only, in dual playfield and for sprites too
        SPRITE_GRID = 16,       // a sprite begins on a multiple of its pixels' size, and of two (Amiberry: anywhere)
        COARSE_SCROLL = 32,     // BPLCON1's two finest bits do nothing
        LATE_SPRITES = 64,      // a sprite that begins before its words of the line have come shows them all the same (Amiberry, and we: the
                                // words of the line before)
        EARLY_END = 128,        // the planes end where the horizontal counter starts again, eight low resolution pixels before the line's end
                                // (nearly always so)
    };
    uint8_t habits = 0;

    // `count` colour clocks of a line from its clock `h` on, and the writes that come in them, in order. Eight pixels ($00RRGGBB) come out of each.
    void run(uint16_t h, int count, const Word *writes, int write_count, uint32_t *out);
    // Whether a write to `reg` is anything to it.
    static bool hears(uint16_t reg) {
        return reg >= 0x140 ? reg <= 0x1be || reg == 0x1e4 || reg == 0x1fc : (reg >= 0x08e && reg <= 0x098) || (reg >= 0x100 && reg <= 0x11e);
    }
    // A write in the present colour clock.
    void write(const Word &write) { put(write.reg, words_of(write)); }
    // CLXDAT, which reading clears.
    uint16_t collisions();
    // BPLCON2's RDRAM: the colour registers are read, by BPLCON3's bank and halves, and not written.
    bool colours_are_read() const { return half & 0x0100; }
    uint16_t colour_read(uint16_t reg);
    // The first pixel inside the display window and the first after it, in super high resolution, as DIWSTRT, DIWSTOP and DIWHIGH name them.
    uint16_t window_start() const { return window[0]; }
    uint16_t window_stop() const { return window[1]; }
    // Whether this one, which comes from outside, may be run in the place of `now`: fits.cpp.
    bool fits(const Lisa &now) const;

private:
    // One sprite's registers and serial converters. The words are left aligned.
    struct Sprite {
        uint64_t data[2], shift[2];
        uint16_t start;         // in super high resolution pixels
        bool attached, armed;
        uint8_t shown, left;    // the pixel now shown, and how long it still is
        RR_HOLE(2);
    };
    // The converters of the odd or the even planes.
    struct Converters {
        uint64_t lane[8];       // the 64 pixels, a byte with a bit per plane each, the first one lowest
        uint16_t age;           // super high resolution pixels since they were loaded
        uint8_t slow;           // a bit lasts 1 << `slow` of them
        bool ready;             // the latched words wait for the scroll comparator
        bool empty;             // nothing but zeros left
        RR_HOLE(3);
    };
    struct Pending {
        uint64_t at, words;     // the time in low resolution pixels, like `now`
        uint16_t reg;
        uint16_t unused[3]{};
    };
    static_assert(ALL_NAMED<Pending>);
    // A colour register written in this colour clock.
    struct Paint {
        uint32_t kept, fresh;
        uint8_t entry;
        uint8_t unused[3]{};
    };
    static_assert(ALL_NAMED<Paint>);

    RR_HOLE(7);
    uint64_t now = 0;
    uint16_t x = 0;             // the horizontal position, in low resolution pixels, and the pixel inside that one
    uint8_t sub = 0;
    uint8_t slow = 2;           // BPLCON0's resolution for new words, as in Converters
    uint16_t con[5] = {0, 0, 0, 0x0c00, 0x0011};
    uint16_t mode = 0;          // BPLCON0 as the colour decoder sees it: at once, before the converters do
    uint16_t bank = 0x0c00;     // BPLCON3 as the colour registers and the border see it: at once
    uint16_t half = 0;          // BPLCON2, for half-brite and RDRAM: earlier than for the priorities
    uint16_t fmode = 0;
    uint16_t diw[3]{};
    uint16_t window[2]{};
    bool window_open = false;
    bool planes_seen = false;   // BPL1DAT was written in this line: before that everything is border
    uint8_t planes_come = 0;    // it was just written: super high resolution pixels until that counts
    uint8_t paints = 0;
    uint8_t busy = 0;           // the sprites, one bit each, that are armed or have pixels left
    RR_HOLE(1);
    uint16_t clxcon[2]{}, clxdat = 0;
    int waiting = 0;
    uint64_t soonest = 0;       // when the first of the writes that wait counts
    uint32_t hold = 0;          // the colour a hold-and-modify pixel changes
    RR_HOLE(4);
    uint64_t data[8]{};
    uint64_t coming[8][8]{};    // all the words as they were when BPL1DAT was written, the last times
    uint8_t coming_next = 0, latch = 0;         // where the next ones go; those the converters may take
    RR_HOLE(6);
    Converters set[2]{};
    Sprite sprite[8]{};
    Paint paint[2]{};
    Pending pending[16]{};
    uint32_t colour[256]{};
    // `shade`: the colours by the planes' bits as BPLCON0 to BPLCON4 made them, for the `painted`th state of the colour registers.
    uint32_t shade[256]{};
    uint64_t shade_of = 0;
    uint32_t painted = 1, shade_painted = 0;

    uint64_t widen(uint16_t reg, uint16_t value) const;
    uint64_t words_of(const Word &write) const;
    void put(uint16_t reg, uint64_t words);
    void later(uint16_t reg, uint64_t words, uint64_t delay);
    void apply_pending();
    void apply(uint16_t reg, uint64_t words);
    void repaint();
    uint32_t *clocks(uint16_t h, int count, uint32_t *out);
    int events(int most);
    void load(int number);
    bool settled() const;
    const Word *words(uint16_t &h, uint16_t end, const Word *writes, const Word *last, uint32_t *&out);
    void stretch(const uint8_t *planes, int phase, int seen_from, int count, uint32_t *out);
    const uint32_t *shades();
    void hold_and_modify(const uint8_t *planes, int phase, int from, int to, uint32_t *out);
    void sprites_over(const uint8_t *planes, int phase, int from, int to, const uint16_t *sprites, uint32_t *out);
    void draw(int count, uint32_t *out);
    template <class Look> void planes_only(int count, uint32_t *out, Look look);
    int next_bits(uint8_t &planes) const;
    void pass(int count);
    bool sprite_pixels(int count, uint16_t *pixels);
    void begun_already(int number);
    int sprite_size() const;
    uint16_t sprite_grid(int size) const { return habits & SPRITE_GRID ? static_cast<uint16_t>(~((size > 2 ? size : 2) - 1)) : uint16_t{0xffff}; }
    uint16_t scroll(int number) const;
    // After how many pixels the scroll comparator finds the same place again.
    int places() const { return (fmode & 3 ? (fmode & 3) == 3 ? 64 : 32 : 16) << slow; }
    void collide(uint8_t planes, uint16_t sprites);
    uint32_t colour_of(uint8_t planes, uint16_t sprites);
    bool halves() const;
    int pairs_before(uint8_t planes) const;
    bool sprite_colour(uint16_t sprites, int behind, uint32_t &out) const;
};

static_assert(ALL_NAMED<Lisa>);

}  // namespace rr_chips
