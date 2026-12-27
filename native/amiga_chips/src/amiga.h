// The machine: Agnus, Denise, Paula, the two CIAs, the keyboard and the ports on one clock, the memory map, and the bus the CPU sees.
//
// Original code (MIT). The CPU is the caller's: it gives the time of each of its bus accesses, and the machine answers with the data and
// the colour clocks the CPU had to wait. Memory is the caller's too (RrMemory), so that a copy of `Machine` and of the RAM is a snapshot.
#pragma once
#include "agnus.h"
#include "cia.h"
#include "denise.h"
#include "keyboard.h"
#include "paula.h"
#include "ports.h"
#include "sound.h"

// Everything a colour clock calls becomes one function, but for what it does once a line: it is run 3.5 million times a second.
#if defined(__GNUC__)
#define RR_FLATTEN __attribute__((flatten))
#define RR_APART __attribute__((noinline))
#else
#define RR_FLATTEN
#define RR_APART
#endif

namespace rr_chips {

class Machine {
public:
    Agnus agnus;
    Denise denise;
    Paula paula;
    Cia cia[2]{Cia{false}, Cia{true}};
    Keyboard keyboard;
    RrPort ports[2]{};
    // Samples written to RrMemory's `samples` since the caller last set it to 0.
    uint32_t samples = 0;
    // Who had the bus in each clock of the line, as far as it has come: 1 is the CPU.
    uint8_t owners[MOST_CLOCKS]{};
    // A frame has ended since the caller last set it to false.
    bool frame_over = false;
    // The ROM never answers at 0 again, whatever CIA A's port says (as Gayle does it on the A600 and the A1200): for a caller whose ROM
    // holds nothing a program could want there.
    bool overlay_over = false;
    // The display windows of the lines since the caller last cleared this, in one box: left, top, right, bottom, in low resolution pixels
    // as DIWSTRT counts them and in lines; right and bottom are the first ones outside. All 0: none was open.
    uint16_t window[4]{};
    // For comparisons: `run` goes clock by clock, every chip in each, and nothing is done ahead. The answers are the same, a frame costs many times more.
    bool by_clock = false;

    // A machine just switched on, its beam at line `v`, clock `h`, and `tick` colour clocks before the CIAs' first tick. `rate`: samples
    // a second, 0 for no sound.
    Machine(uint16_t v, uint16_t h, uint8_t tick, uint32_t rate);
    // Which Amiga this is, to be said before its first clock: the ECS Denise in place of the first one; 60 Hz in place of 50. Agnus is
    // always the ECS one, as in the later Amiga 500.
    void model(bool ecs, bool ntsc);
    uint32_t picture_width() const { return clocks_drawn * pixels(); }

    // One colour clock of all the chips. The picture follows line by line, and a frame's is whole when `frame_over` says so.
    void clock(const RrMemory &memory);
    // `count` of them, the same but for the sound of the last ones, which may come with the next clock; with
    // `count` 0 all of it does.
    void run(const RrMemory &memory, uint32_t count);
    // The CIAs, Paula and the keyboard as they are now: before a caller looks into them or changes them.
    void settle();
    // A read of the CPU: a word at an even address, or a byte. `waited`: the colour clocks the CPU waited.
    uint16_t read(const RrMemory &memory, uint32_t address, bool byte, uint32_t &waited);
    // A write of the CPU. A byte is on both halves of the bus. Returns the clocks waited.
    uint32_t write(const RrMemory &memory, uint32_t address, uint16_t value, bool byte);

    // The same `clocks` clocks from now, without running the machine up to there, if the bus is that predictable; -1: it is not. With
    // `run` for those clocks and the ones waited before anything else but `ahead`.
    int ahead(const RrMemory &memory, uint32_t address, uint32_t clocks, bool byte, bool write, uint16_t &value);
    // Most of what a program asks for: `ahead` for a word it reads from RAM. The clocks waited from bit 16 on, and the word; -1: not that simple.
    int32_t word_ahead(const RrMemory &memory, uint32_t address, uint32_t clocks);

    // The interrupt level the 68000 sees now.
    int interrupt_level() const { return paula.interrupt_level(); }
    // How many clocks can go by in which neither that level nor `frame_over` changes.
    uint32_t still() {
        if (by_clock) return 0;
        const int certain = paula.level_stays();
        if (certain < 3 || (agnus.v == 0 && agnus.h < 0x12)) return certain < 3 || agnus.h >= 15 ? 0 : 3;
        if (late >= quiet || agnus.blitter.running()) return 3;
        return static_cast<uint32_t>(std::max(3, agnus.steady(static_cast<int>(quiet - late))));
    }
    // Who has the bus in the present colour clock.
    uint8_t owner() const { return bus.owner; }
    // With room for two pictures, the one the last complete frame is in.
    uint32_t whole_picture() const { return ~frames & 1; }
    // The channels, and the Blitter's busy and zero flags.
    uint16_t dmaconr() const { return static_cast<uint16_t>(agnus.dmacon | agnus.blitter.busy() << 14 | agnus.blitter.zero() << 13); }

private:
    static constexpr int WRITES = 512;
    enum class Place : uint8_t { Chip, Slow, Fast, Rom, Cia, Custom, Nowhere };

    bool has_sound;
    // The CIAs, the keyboard, Paula and the sound stand still, but for their counting, for `quiet` clocks; `late` of them are not counted yet.
    uint32_t quiet = 0, late = 0;
    bool remembered = true;     // the present colour clock, and what the bus did in it, are among those Denise has to draw
    uint8_t tick;               // colour clocks until the CIAs' next tick
    uint8_t missed = 0;         // the CPU's missed slots in a row
    uint16_t data = 0;          // the last word on the chips' data bus
    // When a chip put one there, and the last one of the CPU's accesses `ahead`, with its time; 0: none.
    uint64_t data_at = 0, ahead_at = 0;
    uint16_t data_ahead = 0;
    Bus bus;
    uint32_t frames = 0;        // the first one has no pulse for CIA A
    uint32_t clocks_drawn = PAL_CLOCKS;         // colour clocks of a line of the picture
    // The clock after the last one drawn on this row, and its line.
    uint32_t row_end = PAL_CLOCKS, last_line = 0;
    // Denise draws many clocks of a line at once: how many wait for her, from which on, and the writes she has to hear in them.
    uint16_t undrawn = 0, undrawn_from = 0, undrawn_line = 0, heard = 0;
    Denise::Write writes[WRITES];
    uint8_t window_news = 2;    // on how many lines more Denise has to be asked for her display window
    Sound sound;

    // Pixels a colour clock has in the picture: high resolution, or super high with the ECS Denise.
    uint32_t pixels() const { return denise.ecs ? FINE_PIXELS : PIXELS; }
    uint32_t advance(const RrMemory &memory, uint32_t most, bool cpu_waits = false);
    void step(const RrMemory &memory);
    void others(const RrMemory &memory);
    uint32_t quiet_clocks(uint16_t raised) const;
    void pay_sound(const RrMemory &memory);
    void keep_sample(const RrMemory &memory, const int16_t sample[2]);
    void remember(const RrMemory &memory);
    void hear(const RrMemory &memory, uint16_t reg, uint16_t value, bool by_bus);
    void draw(const RrMemory &memory);
    void draw_in_row(const RrMemory &memory, uint32_t row, uint32_t frame, uint32_t column, int write_count);
    void note_window(uint16_t v);
    void sound_requests(Requests asked) {
        if (asked.words | asked.restarts) agnus.sound_requests(asked.words, asked.restarts);
    }
    Place place(const RrMemory &memory, uint32_t address) const;
    uint32_t wait(const RrMemory &memory, Place where);
    uint32_t wait_for_bus(const RrMemory &memory);
    uint32_t wait_for_cia(const RrMemory &memory);
    static uint16_t touch(uint8_t *ram, uint32_t address, bool byte, bool write, uint16_t &value);
    uint16_t cia_read(uint32_t address, bool byte);
    void cia_write(uint32_t address, uint16_t value);
    uint16_t beam_ahead(uint16_t reg, uint32_t clocks) const;
    uint16_t custom_read(const RrMemory &memory, uint16_t reg);
    void custom_write(const RrMemory &memory, uint16_t reg, uint16_t value);
};

}  // namespace rr_chips
