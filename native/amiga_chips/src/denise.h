// Denise (OCS, 8362, and ECS, 8373): the words Agnus fetches and the colours become pixels.
//
// Original code (MIT), written from the published hardware description (parallel to serial converters, scroll comparators, the
// display window, sprite converters, the priority control) and settled by observing vAmiga's Denise from outside (register writes and
// fetched words in, pixels out).
//
// `run` draws colour clocks, four high resolution pixels each, or eight super high resolution ones. It listens to the chips' register bus,
// like the chip: the words on it are its `Word`s.
#pragma once
#include "bus.h"

#include <cstdint>

namespace rr_chips {

// High resolution pixels of a colour clock, and super high resolution ones.
constexpr int PIXELS = 4, FINE_PIXELS = 8;
// A half-brite pixel: this bit, and the colour at full strength.
constexpr uint16_t HALF = 0x8000;

class Denise {
public:
    // The ECS's Denise.
    bool ecs = false;
    // Sprites in super high resolution take colours 0 to 15, as in vAmiga, for comparisons with it only: the hardware has 16 to 31 there.
    bool like_vamiga = false;

    // `count` colour clocks of a line from its clock `h` on, and the writes that come in them, in order. N pixels ($0RGB) come out of each:
    // PIXELS or FINE_PIXELS.
    template <int N> void run(uint16_t h, int count, const Word *writes, int write_count, uint16_t *out);
    // One colour clock: the register on the bus and its word.
    template <int N> void clock(uint16_t h, uint16_t reg, uint16_t value, uint16_t *out) {
        const Word write_now = {h, reg, value, true};
        run<N>(h, 1, &write_now, 1, out);
    }
    // Whether a write to `reg` is anything to it.
    static bool hears(uint16_t reg) { return reg >= 0x140 ? reg <= 0x1be || reg == 0x1e4 : (reg >= 0x08e && reg <= 0x098) || (reg >= 0x100 && reg <= 0x11a); }
    // A register write, by the CPU, the Copper or a fetch, in the present colour clock. A colour counts at once; the delays of the
    // others, in low resolution pixels, were observed on vAmiga.
    void write(uint16_t reg, uint16_t value);
    // CLXDAT, which reading clears.
    uint16_t collisions();
    // The columns DIWSTRT, DIWSTOP and DIWHIGH name: the first inside the display window, and the first after it.
    uint16_t window_start() const { return window[0]; }
    uint16_t window_stop() const { return window[1]; }
    // Whether this one, which comes from outside, may be run in the place of `now`: fits.cpp.
    bool fits(const Denise &now) const;

private:
    // How fast a converter shifts, and how often the scroll comparators may load it: a word lasts 16, 8 or 4 low resolution pixels.
    enum class Resolution : uint8_t { Low, High, Super };
    static int phases_of(Resolution speed) { return 15 >> static_cast<int>(speed); }
    // One sprite's registers and serial converters.
    struct Sprite {
        uint16_t start;
        uint16_t half;          // the ECS's one more bit of the position
        uint16_t data[2], shift[2];
        bool attached, armed;
    };
    struct Pending {
        uint64_t at;            // in low resolution pixels, like `now`
        uint16_t reg, value;
        uint32_t unused = 0;
    };
    static_assert(ALL_NAMED<Pending>);
    // The colour register a pixel shows, and whether that is a sprite's.
    struct Choice {
        uint16_t index;
        bool of_sprite;
    };

    static constexpr uint64_t NOTHING = UINT64_MAX;

    RR_HOLE(6);
    uint64_t now = 0;
    uint16_t x = 0x1c6;         // the horizontal position, in low resolution pixels
    uint16_t con[4]{};
    uint16_t mode = 0;          // BPLCON0 as the colour decoder sees it: at once, before the converters do
    Resolution resolution = Resolution::Low;    // of new words
    Resolution fine[2]{};       // of the words now in the converters (odd planes, even planes)
    bool ready[2]{};            // words waiting for the scroll comparators (odd planes, even planes)
    bool window_open = false;
    bool planes_seen = false;   // BPL1DAT was written in this line: before that everything is border
    bool planes_come = false;   // BPL1DAT is being written in this very clock: its last pixel is display already (observed on vAmiga)
    uint8_t busy = 0;           // the sprites, one bit each, that are armed or have pixels left
    RR_HOLE(1);
    uint16_t window[2]{};
    uint16_t data[6]{};
    uint16_t latch[6]{};        // all the words as they were when BPL1DAT was written
    uint16_t coming[8][6]{};    // the same, on their way there
    uint16_t coming_next = 0;
    RR_HOLE(4);
    // The converters of the odd planes and of the even ones: four bits a pixel, the next one on top, a bit of it for each of the three planes.
    uint64_t lane[2]{};
    uint16_t colour[32]{};
    uint16_t hold = 0;          // the colour a hold-and-modify pixel changes
    uint16_t clxcon = 0, clxdat = 0;
    RR_HOLE(2);
    // What `collide` was last asked: the same again adds nothing.
    uint64_t asked = NOTHING;
    int waiting = 0;
    RR_HOLE(4);
    uint64_t soonest = 0;       // when the first of the writes that wait counts
    Sprite sprite[8]{};
    Pending pending[16]{};

    template <int N> uint16_t *clocks(uint16_t h, int count, uint16_t *out);
    template <int N> uint16_t *pixels(int count, uint16_t *out);
    template <int N> uint16_t *pixel(uint16_t *out);
    template <int N> uint16_t *like_the_one_before(int count, uint16_t *out);
    template <int N, bool HIGH> uint16_t *playfields(int count, bool drawing, uint16_t *out);
    template <int N> const Word *words(uint16_t &h, uint16_t end, const Word *writes, const Word *last, uint16_t *&out);
    template <int N, bool HIGH> uint16_t *line_of(const uint8_t *planes, int count, uint16_t *out);
    bool sprites_of(int count, uint16_t *pixels);
    void collide_all(const uint8_t *planes, int count);
    bool pixels_left() const;
    uint16_t next_sprite_pixels();
    void later(uint16_t reg, uint16_t value, uint64_t delay);
    void apply_pending();
    void apply(uint16_t reg, uint16_t value);
    int undisturbed() const;
    bool super() const { return ecs && ((mode & 0x0040) || fine[0] == Resolution::Super || fine[1] == Resolution::Super); }
    void start_pixel();
    void load(int set);
    uint64_t lane_of(const uint16_t words[6], int set) const;
    void low_resolution_pixel(uint16_t out[2]);
    void super_pixel(uint16_t *out, int count);
    uint16_t sprite_pixels(uint16_t half);
    void collide(uint16_t planes, uint16_t sprites);
    Choice choose(uint16_t planes, uint16_t sprites) const;
    uint16_t colour_of(uint16_t planes, uint16_t sprites);
    // The colours of the playfields' pixels, by their planes, where no pixel's depends on the one before.
    void playfield_colours(uint16_t (&to)[64]) const;
    // Super high resolution, which only the ECS's Denise has.
    bool splits() const;
    // Outside the display window: BPLCON3 (ECS) can make the border black.
    bool black_border() const;
    // Inside the display window, with bitplane data in this line.
    bool shown() const { return window_open && planes_seen; }
    uint16_t border() { return hold = colour[0], black_border() ? uint16_t{0} : hold; }
    uint16_t shift_out(int set);
    uint16_t shift_out(int set, uint16_t planes);
};

static_assert(ALL_NAMED<Denise>);

}  // namespace rr_chips
