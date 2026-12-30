// The machine: Agnus or Alice, Denise or Lisa, Paula, the two CIAs, the disk drive, the keyboard and the ports on one clock, the memory map, and the bus the CPU sees.
//
// Original code (MIT). The CPU is the caller's: it gives the time of each of its bus accesses, and the machine answers with the data and
// the colour clocks the CPU had to wait. Memory is the caller's too (RrMemory), so that a copy of `Machine` and of the RAM is a snapshot.
#pragma once
#include "agnus.h"
#include "cia.h"
#include "denise.h"
#include "disk.h"
#include "keyboard.h"
#include "lisa.h"
#include "paula.h"
#include "ports.h"
#include "sound.h"

// With clang's link time optimisation this one becomes a part of its caller in another file, whatever its size.
#ifdef __clang__
#define RR_INTO_CALLER __attribute__((always_inline))
#else
#define RR_INTO_CALLER
#endif

namespace rr_chips {

RR_ALL_NAMED_FROM_HERE
class Machine {
public:
    Agnus agnus;
    Denise denise;
    Lisa lisa;                  // the Amiga 1200's, in place of Denise
    Paula paula;
    Cia cia[2]{Cia{false}, Cia{true}};
    Keyboard keyboard;
    Disk disk;
    RrPort ports[2]{};
    Pad pads[2];
    // Samples written to RrMemory's `samples` since the caller last set it to 0.
    uint32_t samples = 0;
    // Who had the bus in each clock of the line, as far as it has come: 1 is the CPU.
    uint8_t owners[MOST_CLOCKS]{};
    // A frame has ended since the caller last set it to false.
    bool frame_over = false;
    // The ROM never answers at 0 again, whatever CIA A's port says (as Gayle does it on the A600 and the A1200): for a caller whose ROM
    // holds nothing a program could want there.
    bool overlay_over = false;
    RR_HOLE(1);
    // The display windows of the lines since the caller last cleared this, in one box: left, top, right, bottom, in super high resolution
    // pixels (four to one that DIWSTRT counts) and in lines; right and bottom are the first ones outside. All 0: none was open.
    uint16_t window[4]{};
    // For comparisons: `run` goes clock by clock, every chip in each, and nothing is done ahead. The answers are the same, a frame costs many times more.
    bool by_clock = false;

    // A machine just switched on, its beam at line `v`, clock `h`, and `tick` colour clocks before the CIAs' first tick. `rate`: samples
    // a second, 0 for no sound.
    Machine(uint16_t v, uint16_t h, uint8_t tick, uint32_t rate);
    // Which Amiga this is, to be said before its first clock: the ECS Denise in place of the first one; 60 Hz in place of 50. Agnus is
    // always the ECS one, as in the later Amiga 500. An Amiga 1200, made one first, only takes the 60 Hz.
    void model(bool ecs, bool ntsc);
    // An Amiga 1200, to be said before its first clock: Alice and Lisa, PAL unless `model` says otherwise, and a CPU with a bus of 32 bits (`read_long`, `write_long`).
    void make_1200();
    bool is_1200() const { return aga; }
    uint32_t picture_width() const { return clocks_drawn * pixels(); }

    // One colour clock of all the chips. The picture follows line by line, and a frame's is whole when `frame_over` says so.
    void clock(const RrMemory &memory);
    // `count` of them, the same but for the sound of the last ones, which may come with the next clock; with
    // `count` 0 all of it does.
    void run(const RrMemory &memory, uint32_t count);
    // The CIAs, Paula and the keyboard as they are now: before a caller looks into them or changes them.
    void settle();
    void catch_up();
    // A read of the CPU: a word at an even address, or a byte. `waited`: the colour clocks the CPU waited.
    uint16_t read(const RrMemory &memory, uint32_t address, bool byte, uint32_t &waited);
    // A write of the CPU. A byte is on both halves of the bus. Returns the clocks waited.
    uint32_t write(const RrMemory &memory, uint32_t address, uint16_t value, bool byte);

    // 32 bits in one clock of the bus, at an address divisible by four: an Amiga 1200's chip RAM, ROM and fast RAM.
    uint32_t read_long(const RrMemory &memory, uint32_t address, uint32_t &waited);
    uint32_t write_long(const RrMemory &memory, uint32_t address, uint32_t value);
    // Waits for the part of the E clock in which a CIA answers. Returns the colour clocks that took.
    uint32_t wait_for_cia(const RrMemory &memory);
    // A write to a register of Denise or Lisa from outside the bus, for the state a machine starts in.
    void video_write(uint16_t reg, uint16_t value) {
        if (heard < WRITES) writes[heard++] = {agnus.h, reg, value, false};
    }

    // A disk goes into df0, whose tracks are RrMemory's `disk`, or the one there comes out.
    void insert_disk(const RrMemory &memory, bool there, bool read_only);

    // What the 68000's RESET instruction does to the chips.
    void restart(const RrMemory &memory);

    // An access of the CPU `clocks` clocks from now: 1 or 2 bytes, or 4 where `read_long` may. Returns the clocks it waits. If the bus is that
    // predictable the machine does not run up to there: with `run` for those clocks and the ones waited before anything else but `access`.
    uint32_t access(const RrMemory &memory, uint32_t address, uint32_t clocks, uint32_t kind, RrAccess &with);
    // Most of what a 68000's program asks for: `access` for a word it reads from RAM, and only where the machine need not run. The clocks waited
    // from bit 16 on, and the word; -1: not that simple. Not on an Amiga 1200.
    int32_t word_ahead(const RrMemory &memory, uint32_t address, uint32_t clocks);
    // The interrupt level and the rest, as rr_machine_state has them.
    uint32_t state() const { return static_cast<uint32_t>(interrupt_level()) | frame_over << 3 | whole_picture() << 4; }

    // Whether this one, which comes from outside, may be run in the place of `now`: fits.cpp.
    bool fits(const Machine &now, const RrMemory &memory) const;

    // The lines of the pads after a change of their buttons, or of a pin a program drives.
    void follow_pads();

    // The interrupt level the CPU sees now.
    int interrupt_level() const { return paula.interrupt_level(); }
    // How many clocks can go by in which neither that level nor `frame_over` changes.
    uint32_t still() {
        if (by_clock) return 0;
        // The Amiga 1200's level is the one of this very clock.
        if (aga) return std::min(quiet - late, agnus.nothing_raised());
        const int certain = paula.level_stays();
        if (certain < 3 || agnus.now + 3 >= frame_ends_by) return 0;
        if (agnus.v == 0 && agnus.h < 0x12) return agnus.h >= 15 ? 0 : 3;
        if (late >= quiet || agnus.blitter.running()) return 3;
        return static_cast<uint32_t>(std::max(3, agnus.calm(static_cast<int>(quiet - late))));
    }
    // Who has the bus in the present colour clock.
    uint8_t owner() const { return bus.owner; }
    // With room for two pictures, the one the last complete frame is in.
    uint32_t whole_picture() const { return ~frames & 1; }
    // The channels, and the Blitter's busy and zero flags.
    uint16_t dmaconr() const { return static_cast<uint16_t>(agnus.dmacon | agnus.blitter_busy() << 14 | agnus.blitter.zero() << 13); }

private:
    static constexpr int WRITES = 512;
    // More clocks than any beam takes for its frame: the most lines it can be told, each as long as one can be.
    static constexpr uint64_t LONGEST_FRAME = uint64_t{0x801} * MOST_CLOCKS;
    enum class Place : uint8_t { Chip, Slow, Fast, Rom, Cia, Custom, Nowhere, Board, BoardRom };

    RR_IS_1200(aga);
    bool has_sound;
    bool board_asks = false;    // another board holds the level 2 line
    // The CIAs, the keyboard, Paula and the sound stand still, but for their counting, for `quiet` clocks; `late` of them are not counted yet.
    uint32_t quiet = 0, late = 0;
    bool remembered = true;     // the present colour clock, and what the bus did in it, are among those Denise has to draw
    uint8_t tick;               // colour clocks until the CIAs' next tick
    uint8_t missed = 0;         // the CPU's missed slots in a row
    RR_HOLE(1);
    uint16_t data = 0;          // the last word on the chips' data bus
    bool data_owed = false;     // it is the Blitter's `last_word`
    RR_HOLE(5);
    // When a chip put one there, and the last one of the CPU's accesses `ahead`, with its time; 0: none.
    uint64_t data_at = 0, ahead_at = 0;
    // The frame is given to the caller at this clock at the latest: a program can keep the beam from the place where one ends, with lines of 18 clocks or
    // fewer (BEAMCON0, HTOTAL), and the caller's window must go on answering.
    uint64_t frame_ends_by = LONGEST_FRAME;
    uint16_t data_ahead = 0;
    RR_HOLE(6);
    Bus bus;
    uint32_t frames = 0;        // the first one has no pulse for CIA A
    uint32_t clocks_drawn = PAL_CLOCKS;         // colour clocks of a line of the picture
    // The clock after the last one drawn on this row, and its line.
    uint32_t row_end = PAL_CLOCKS, last_line = 0;
    // Denise draws many clocks of a line at once: how many wait for her, from which on, and the writes she has to hear in them.
    uint16_t undrawn = 0, undrawn_from = 0, undrawn_line = 0, heard = 0;
    uint16_t frame_lines = 313;     // of the frame before
    RR_HOLE(6);
    Word writes[WRITES]{};
    uint8_t window_news = 2;    // on how many lines more Denise has to be asked for her display window
    RR_HOLE(7);
    Sound sound;
    uint16_t disk_news = 0;     // the disk's interrupts from a write, for the next clock
    bool is_ntsc = false;       // as `model` was told
    bool begun_again = false;   // vAmiga's RESET: this frame gives CIA A no pulse, as the first one of all
    RR_HOLE(4);

    // Pixels a colour clock has in the picture: high resolution, or super high with the ECS Denise or Lisa.
    uint32_t pixels() const { return aga ? Lisa::PIXELS : denise.ecs ? FINE_PIXELS : PIXELS; }
    bool hears(uint16_t reg) const { return aga ? Lisa::hears(reg) : Denise::hears(reg); }
    int ahead(const RrMemory &memory, uint32_t address, uint32_t clocks, uint32_t bytes, bool write, uint32_t &value);
    uint32_t access_now(const RrMemory &memory, uint32_t address, uint32_t clocks, uint32_t bytes, bool write, RrAccess &with);
    uint32_t advance(const RrMemory &memory, uint32_t most, bool cpu_waits = false, uint32_t before = 0);
    void step(const RrMemory &memory);
    void others(const RrMemory &memory);
    void end_frame(const RrMemory &memory);
    uint16_t disk_clock(const RrMemory &memory);
    void from_the_top(const RrMemory &memory);
    void disk_requests() { agnus.disk_requests(disk.slots(), disk.to_ram(), disk.word()); }
    bool words_align() const { return paula.adkcon & 0x0400; }
    uint32_t quiet_clocks(uint16_t raised, bool every_line) const;
    void board_done(const RrBoard &board);
    uint32_t board_access(const RrMemory &memory, uint32_t address, uint32_t bytes, bool write, uint32_t value);
    void pay_sound(const RrMemory &memory);
    void follow_picture(const RrMemory &memory);
    void keep_sample(const RrMemory &memory, const int16_t sample[2]);
    void remember(const RrMemory &memory);
    void hear(const RrMemory &memory, const Word &write);
    void draw(const RrMemory &memory);
    void draw_in_row(const RrMemory &memory, uint32_t row, uint32_t frame, uint32_t column, int write_count);
    template <class Pixel, class Chip> void draw_in(Pixel *picture, uint32_t pictures, uint32_t row, uint32_t frame, uint32_t column, Chip draw);
    void note_window(uint16_t v);
    void sound_requests(Requests asked) {
        if (asked.words | asked.restarts) agnus.sound_requests(asked.words, asked.restarts);
    }
    Place place(const RrMemory &memory, uint32_t address) const;
    void run_some(const RrMemory &memory, uint32_t count);
    void went_ahead();
    void on_bus(uint16_t word) { data = word, data_owed = false; }
    uint16_t last_on_bus(const RrMemory &memory);
    uint32_t wait(const RrMemory &memory, Place where);
    // Observed on vAmiga: a write to the clock's addresses waits for the chips' bus like one to the chips, a read does not.
    static Place met(Place where, uint32_t address, bool write) { return write && where == Place::Nowhere && address >> 16 == 0xdc ? Place::Custom : where; }
    uint16_t get(const RrMemory &memory, Place where, uint32_t address, bool byte);
    void put(const RrMemory &memory, Place where, uint32_t address, uint16_t value, bool byte);
    uint32_t wait_for_bus(const RrMemory &memory);
    void same_slot(const RrMemory &memory, uint32_t address);
    static uint16_t touch(uint8_t *ram, uint32_t address, uint32_t bytes, bool write, uint32_t &value);
    uint16_t cia_read(uint32_t address, bool byte);
    void cia_write(const RrMemory &memory, uint32_t address, uint16_t value);
    uint16_t beam_ahead(uint16_t reg, uint32_t clocks) const;
    uint16_t custom_read(const RrMemory &memory, uint16_t reg);
    void custom_write(const RrMemory &memory, uint16_t reg, uint16_t value);
};
RR_ALL_NAMED_TO_HERE

}  // namespace rr_chips
