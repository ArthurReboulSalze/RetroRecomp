// Agnus (OCS/ECS, PAL and NTSC), and the Amiga 1200's Alice (AGA): the beam, and who has the chip bus at every colour clock.
//
// Original code (MIT), written from the published hardware description (fixed DMA slots, data fetch units, sprite DMA, the Copper's
// instructions) and settled by observing vAmiga's Agnus from outside (register writes in, bus owner, address and data out).
//
// `clock` moves the beam by one colour clock and says what the bus did in it. What it does not use is the CPU's.
#pragma once
#include <algorithm>
#include <bit>
#include <iterator>

#include "blitter.h"
#include "bus.h"
#include "copper.h"

namespace rr_chips {

// Colour clocks of a PAL line.
constexpr uint16_t PAL_CLOCKS = 227;
// The longest line any Agnus makes.
constexpr int MOST_CLOCKS = 257;

// FMODE: scan doubling of the bitplanes.
constexpr uint16_t PLANES_TWICE = 0x4000;

// What `Agnus::leap` tells the machine.
struct Leap {
    Word *words;                // room for the words the other chips hear, but the last clock's; moved behind the last one
    uint8_t *owners;            // who had the bus, by the clock of the line, where it was not free
    // How many slots in a row a CPU that waits for the bus has missed: then the leap ends with the first free one. Null: none waits.
    uint8_t *missed;
    int before;                 // the first of them that counts
    Bus last;                   // the last clock
    uint16_t data = 0, data_h = 0;      // the last word on the data bus, and its clock; 0: there was none
    bool data_owed = false;             // it is the Blitter's `last_word` once that has paid
};

class Agnus {
public:
    // How many slots in a row the Blitter may take from a CPU that waits.
    static constexpr int CPU_PATIENCE = 3;
    uint64_t now = 0;
    uint16_t h = 0, v = 0;
    uint16_t dmacon = 0;
    // What vAmiga does and the hardware does not, for comparisons with it only: a Copper whose DMA comes on in an odd clock works in odd clocks
    // until it finds one taken or the first line with an odd number of them ends, and a change of DMACON's master, sprite or disk bit lets sprites fetch in
    // the rest of its line, but for the very next clock, even at the top of the frame.
    bool like_vamiga = false;
    // The CPU has waited long enough: the Blitter, unless it is told to be greedy, leaves it a slot.
    bool hold_blitter = false;
    Blitter blitter;
    Copper copper;

    Agnus() { measure(); }

    // BPLCON0 asks for the beam of a genlock. There is none: programs read the line it was asked in, and its first clock, until they ask no more.
    bool waits_for_genlock = false;
    uint16_t line_held() const { return held_line; }

    // The Amiga 1200's Alice (8374), to be said before the first clock: eight planes, fetches of two or four words (FMODE), scan doubling.
    void make_alice() {
#ifndef RR_CHIPS_MODEL
        aga = blitter.alice = true;
#endif
        plan_fetches();
    }
    // An NTSC Agnus, to be said before the first clock.
    bool is_pal() const { return beamcon0 & 0x0020; }       // the 50 Hz picture is asked for, whatever the crystal
    void make_ntsc() { beamcon0 = 0, measure(); }
    // Moves the beam by one colour clock.
    Bus clock(ChipRam ram);
    // How many of the next `most` clocks are steady: nobody but the bitplanes and the Blitter wants the bus in them, and no comparator finds
    // anything. `leap` does such clocks at once and returns how many: it stops early after one in which a blit ends.
    int steady(int most) {
        if (h + 1 >= steady_end) find_steady();
        return std::min(most, steady_end - h - 1);
    }
    // The same, but for the bitplanes' comparators and the refresh: where the Blitter stands still `leap` sees to those as it goes.
    int calm(int most) {
        if (h + 1 >= calm_end) find_calm();
        return std::min(most, calm_end - h - 1);
    }
    // How many of the next clocks raise no interrupt, for certain: neither a blit's end does, nor a MOVE of the Copper to INTREQ or INTENA, nor a word for Paula.
    uint32_t nothing_raised() const {
        // Steady clocks bring neither the Copper nor a word; with a Blitter at work it is not worth looking further.
        if (blitter.running() && steady_left() > 0) return static_cast<uint32_t>(std::min(steady_left(), blitter.clocks_left() + 2));
        if (raised_next[0] | raised_next[1]) return 0;
        int most = copper.sleeps_until(*this) - h - 1;
        // The first word of a sound can.
        if (sound_wanted) most = std::min(most, next_sound_slot() - h - 1);
        // And so can the last word of a transfer of the disk.
        if (disk_wanted && h < 0x0b) most = std::min(most, std::max(h + 1, 0x07) - h - 1);
        // A write to DMACON may be among those that wait.
        if (waiting) most = copper_dma() ? std::min(most, 2) : 0;
        if (blitter.running()) most = std::min(most, blitter.clocks_left() + 2);
        return static_cast<uint32_t>(most);
    }
    // How many are, as far as `steady` found out; and with a Blitter that stands still, how many clocks in a row the bitplanes have, from the
    // one `clocks` from now on, if no fetch unit is the last; and whether one of them may read this address up to there.
    int steady_left() const { return steady_end - h - 1; }
    uint32_t planes_in_a_row(uint32_t clocks = 1) const {
        const int row = fetching ? std::countr_one(std::rotr(fetches, static_cast<int>((fetch_clock + clocks - 1) & 31))) : 0;
        return row < 32 ? static_cast<uint32_t>(row) : MOST_CLOCKS;
    }
    bool will_fetch_from(uint32_t address, uint32_t clocks, uint32_t chip_size) const {
        if (!fetching) return false;
        // All eight at once: a compiler makes two steps of it.
        uint32_t hit = 0;
        for (const uint32_t first : plane) hit |= ((address + 1 - (first & ~7u)) & (chip_size - 1)) < clocks + 17;
        return hit;
    }
    int leap(ChipRam ram, int count, Leap &leap);
    // A write to a custom register ($000 to $1FE), by the CPU or the Copper, in the present colour clock.
    void write(uint16_t reg, uint16_t value);
    // What Paula asks for after its own clock: words, and channels that begin their sample again (a bit per channel).
    void sound_requests(uint8_t words, uint8_t restarts);
    // The slots the disk controller wants, and the word for the first of them where they are writes to RAM. She gives them as they come.
    void disk_requests(uint8_t slots, bool to_ram, uint16_t word) {
        if (slots != disk_wanted) restless();
        disk_wanted = slots, disk_to_ram = to_ram, disk_word = word;
    }
    // The interrupts Agnus raised in the clock that has just passed, as INTREQ bits.
    uint16_t interrupts() const { return raised; }

    // Whether this one, which comes from outside, may be run in the place of `now`: fits.cpp.
    bool fits(const Agnus &now) const;
    uint8_t disk_wants() const { return disk_wanted; }

    // Lines of this frame, colour clocks of this line.
    uint16_t lines() const { return lines_now; }
    uint16_t clocks() const { return clocks_now; }
    // The end of a line with an odd number of clocks (PAL, and every other line in NTSC): in the first of these the Copper gets nothing, and
    // nobody else does; the second is its last. A line with an even number has no such clock: every even one is the same.
    uint16_t copper_blocked() const { return blocked_now; }
    uint16_t copper_last() const { return blocked_now == UINT16_MAX ? UINT16_MAX : static_cast<uint16_t>(blocked_now + 1); }
    bool long_line() const { return is_long_line; }     // LOL (NTSC)
    bool long_frame() const { return is_long; }         // LOF: this frame is a long one
    bool was_long() const { return last_was_long; }     // and the frame before
    bool window_is_open() const { return window_open; }
    bool interlaced() const;
    bool disk_dma() const;
    bool bitplane_dma() const;
    bool copper_dma() const;
    // What a WAIT of the Copper sees. Observed on vAmiga: while the Blitter is held for the CPU with its last write to do, it is not done.
    // A blit asked for and not begun yet counts too.
    bool blitter_works() const;
    // The busy flag as DMACONR shows it. Alice raises it with the write that starts the blit (Amiberry 8.6.0, and
    // Retro-Recomp's vAmiga): a 68EC020 running from its cache reads the flag before the blit begins (Super Stardust's texts).
    bool blitter_busy() const;

private:
    // A register write that takes effect some clocks later.
    struct Pending {
        uint64_t at;
        uint16_t reg, value;
        uint32_t unused = 0;
    };
    static_assert(ALL_NAMED<Pending>);
    struct Sprite {
        uint32_t pointer;
        uint16_t start, stop;
        bool on;
        bool doubled;           // SPRxPOS's bit 7: every line twice, where FMODE says so
        RR_HOLE(6);
        uint64_t written;       // when a write to SPRxCTL last took effect
    };

    RR_HOLE(3);
    int steady_end = 0, calm_end = 0;           // the first clock of this line not known to be steady, and not known to be calm
    uint16_t dmacon_changed = UINT16_MAX;       // the line of DMACON's last change, and when
    RR_HOLE(2);
    uint64_t dmacon_changed_at = 0;
    uint16_t dmacon_before[2]{};                // two clocks and one clock ago
    bool by_copper = false;                     // the write under way is the Copper's
    RR_HOLE(3);
    int waiting = 0;
    RR_HOLE(4);
    Pending pending[16]{};
    RR_IS_1200(aga);
    RR_HOLE(1);
    uint16_t bplcon0 = 0;
    uint16_t held_line = 0;
    // Alice: FMODE, BPLCON0's resolution as her fetch units have it, and the words of a bitplane's fetch and of a sprite's.
    uint16_t resolution = 0;
#if RR_CHIPS_MODEL == 500
    static constexpr uint16_t fmode = 0;
    static constexpr uint8_t plane_words = 1, sprite_words = 1;
    RR_HOLE(4);
#else
    uint16_t fmode = 0;
    uint8_t plane_words = 1, sprite_words = 1;
#endif
    // The ECS's beam control, HTOTAL and VTOTAL: the last clock of a line, the last line of a frame.
    uint16_t beamcon0 = 0x0020, htotal = 0xff, vtotal = 0x7ff, vbstop = 0;
    bool is_long_line = false, is_long = true, last_was_long = true;
    RR_HOLE(1);
    // What follows from these (`measure`): the lines of a frame, the clocks of a line, the clock from which on the sprites' comparators look
    // at the next line, the first line of sprite DMA, and whether bitplane fetches may begin and end anywhere in the line.
    uint16_t lines_now = 0, clocks_now = 0, blocked_now = 0, sprite_next = 0, sprite_first = 0;
    bool no_limits = false;
    // The plane fetched at each clock of a fetch unit, 0 for none; the unit's last clock (7, 15 or 31), and the clocks a plane's turn takes.
    uint8_t unit[32]{}, unit_last = 7, per_plane = 8;
    RR_HOLE(3);
    uint32_t fetches = 0;                       // a bit for each clock with one
    uint8_t planes_fetched = 0;
    RR_HOLE(3);
    uint32_t apart = UINT32_MAX;                // what the planes fetch in this line is not what the Blitter writes: the line, and the number of the Blitter's areas

    uint32_t plane[8]{};
    int16_t modulo[2]{};
    // First line, and the line after the last. Never written: 0 and 0, which open nothing.
    uint16_t window[2]{};
    bool window_open = false;
    RR_HOLE(1);
    uint16_t fetch_start = 0, fetch_stop = 0;
    bool fetch_wanted = false;                  // the beam passed DDFSTRT and not DDFSTOP yet
    bool fetch_allowed = true, fetch_edge = false;
    bool fetch_enabled = false;                 // DMA and window, as seen by the fetch units
    // Fetch units keep sprites out, whatever they fetch. Observed on vAmiga: until the end of the line, and all
    // through the next one if the last unit goes on into it.
    bool sprites_barred = false;
    RR_HOLE(1);
    // The last control word a sprite fetched: its register, and when.
    uint16_t sprite_loaded = 0;
    RR_HOLE(6);
    uint64_t sprite_loaded_at = 0;
    uint8_t dma_past = 0, window_past = 0;      // bitplane DMA and the window now (bit 0) and in the clocks before
    bool window_opened = false;                 // the window opened with this line
    bool fetch_ends = false, fetching = false;
    // Fetch units go by without DMA. Observed on vAmiga: where the line before had no DDFSTOP, they start at $18 of this one with or
    // without DMA, and DMA joins them at once.
    bool silent = false;
    bool stop_asked = false, last_unit = false;
    uint8_t fetch_clock = 0;
    uint8_t units_from = 0;                     // where in the line the fetch began, counted to 32 like the longest unit
    uint16_t last_refresh = 0;                  // the line's last clock, which is a refresh
    // Observed on vAmiga: a long line that VPOSW cuts short after its first clock has no refresh at its end.
    bool cut_short = false;
    RR_HOLE(3);
    Sprite sprite[8]{};
    // The sound channels' pointers, AUDxLC, and the channels that wait for a word.
    uint32_t sound[4]{}, sound_start[4]{};
    uint8_t sound_wanted = 0;
    RR_HOLE(3);
    // The disk's pointer, DSKPT, and what its controller wants.
    uint32_t disk = 0;
    uint8_t disk_wanted = 0;
    bool disk_to_ram = false;
    uint16_t disk_word = 0;
    uint16_t raised = 0;                        // interrupts for Paula, from this clock
    uint16_t raised_next[2]{};
    RR_HOLE(6);

    bool dma(uint16_t channel) const;
    bool starts_blit(bool asked) const;
    void measure();
    void plan_fetches();
    // What one fetch brings under two bits of FMODE.
    static Bus wide_read(ChipRam ram, uint32_t address, int mode) {
        Bus bus;
        bus.address = address, bus.data = ram.read(address);
        bus.all = uint64_t{bus.data} << 48;
        if (mode & 3) bus.all = wide_words(ram, address, mode & 3), bus.words = WORDS[mode & 3];
        return bus;
    }
    static constexpr uint8_t WORDS[4] = {1, 2, 2, 4};
    static uint64_t wide_words(ChipRam ram, uint32_t address, int mode);
    bool planes_apart(ChipRam ram);
    int leap_owing(ChipRam ram, int count, Leap &leap);
    int leap_with_blitter(ChipRam ram, int count, Leap &leap);
    void find_steady();
    void find_calm();
    void restless() { steady_end = calm_end = 0; }
    template <bool one> void leap_by_units(ChipRam ram, int count, Leap &leap);
    int next_sprite_slot() const;
    // The next clock of this line that a sound channel wants.
    int next_sound_slot() const {
        const int past = h < 0x0d ? 0 : std::min((h - 0x0d) / 2 + 1, 4), wanted = sound_wanted >> past;
        return wanted ? 0x0d + 2 * (past + std::countr_zero(static_cast<unsigned>(wanted))) : clocks_now;
    }
    void next_line();
    void window_edges();
    void fetch_limits(uint16_t clock);
    void fetch_gate();
    void begin_fetching();
    int fetch_step();
    Bus fetch_plane(ChipRam ram, int number);
    // The next word of plane `n`, from 0 on, at clock `at` of a fetch unit. The line's last one takes the pointer to the next line.
    // `one`: FMODE asks for nothing but one word, as ever on the Amiga 500.
    template <bool one = false> Bus plane_word(ChipRam ram, int n, int at) {
        // With FMODE's scan doubling all planes take BPL1MOD on the lines that are as even as the window's first, and BPL2MOD on the others.
        const int set = !one && fmode & PLANES_TWICE ? (v ^ window[0]) & 1 : n & 1;
        const int skip = last_unit && at >= unit_last + 1 - per_plane ? modulo[set] : 0;
        Bus bus = wide_read(ram, plane[n], one ? 0 : fmode);
        bus.owner = static_cast<uint8_t>(OWNER_BITPLANE + n);
        bus.reg = static_cast<uint16_t>(0x110 + 2 * n);
        plane[n] = (plane[n] + static_cast<uint32_t>(2 * (one ? 1 : plane_words) + skip)) & POINTER_MASK;
        return bus;
    }
    Bus sound_slot(ChipRam ram);
    Bus disk_slot(ChipRam ram);
    uint16_t sprite_line() const;
    void sprite_edges();
    Bus sprite_slot(ChipRam ram);
    void sprite_control(int number, bool second, uint16_t value);
    Bus copper_slot(ChipRam ram);
    bool holds_blitter() const;
    Bus blitter_slot(ChipRam ram, bool free);
    void later(uint16_t reg, uint16_t value, uint64_t delay);
    void lose_pending(uint16_t reg, bool both);
    void apply_pending();
    void apply(uint16_t reg, uint16_t value);
};

static_assert(ALL_NAMED<Agnus>);

inline bool Copper::may_act(const Agnus &agnus) const {
    if (state == State::Stopped || ((agnus.h & 1) != odd && agnus.h < agnus.copper_blocked())) return false;
    if (state != State::Waiting) return true;
    // A WAIT for a line further down has nothing to compare in this one.
    const int mask = (words[1] >> 8 & 0x7f) | 0x80;
    return (agnus.v & mask) >= (words[0] >> 8 & mask);
}

}  // namespace rr_chips
