// The Blitter of the Amiga's Agnus (OCS/ECS) and of Alice (AGA), one bus slot at a time.
//
// Original code (MIT), written from the published description of the hardware: the registers, the channel sequences, the shifter,
// the 256 logic functions, area fill and line mode. It is not a port of an emulator. Where the documents leave a choice open, the
// choice was made by observing vAmiga's Blitter from outside (its registers in, its bus accesses out).
//
// The owner of the bus calls `slot` once per colour clock the blit is running, and says whether the Blitter may have the bus.
#pragma once
#include "bus.h"
#include "chip_ram.h"
#include "rr_amiga_chipset.h"

#include <algorithm>
#include <iterator>

namespace rr_chips {

struct Slot {
    uint32_t kind;          // RR_BLIT_WAITING and the others of the C interface
    uint32_t address;
    uint16_t data;
};

// A game's player is built for one Amiga: RR_CHIPS_MODEL, 500 or 1200, makes the choice a constant, and the compiler leaves the other's branches
// out. Without it (the tests, check/, a player for any game) the machine is chosen when it is switched on. The lines that read it are the same.
#ifdef RR_CHIPS_MODEL
static_assert(RR_CHIPS_MODEL == 500 || RR_CHIPS_MODEL == 1200);
#define RR_IS_1200(name) static constexpr bool name = RR_CHIPS_MODEL == 1200; RR_HOLE(1)
#else
#define RR_IS_1200(name) bool name = false
#endif

// The whole state of a blit under way: a plain value, so that a copy of it is a snapshot.
class Blitter {
public:
    RrBlitRegisters registers{};
    // Alice's: busy until the last word is written.
    RR_IS_1200(alice);

    // Writes BLTBDAT: the shifter takes the word at once, with the shift BLTCON1 holds then.
    void write_b_data(uint16_t value);
    // A write to one of the Blitter's registers ($040 to $074). BLTSIZE and BLTSIZH set the size; `start` is the caller's, some clocks later.
    void write_register(uint16_t reg, uint16_t value);
    // Starts the blit the registers describe (a write to BLTSIZE).
    void start();
    // `start`, with the two free slots a blit begins with.
    void start_with_lead() { start(), lead = 2; }

    // The blit still needs slots.
    bool running() const { return is_running; }
    // The busy flag of DMACONR, which falls before the last word is written; Alice's falls after it.
    bool busy() const { return is_busy || after || (alice && is_running && last_write()); }
    // What a WAIT of the Copper sees: the busy flag, a slot later.
    bool busy_for_copper() const { return busy() || tail == 2; }
    // The interrupt comes two clocks after this falls. Alice's too, though she stays busy longer.
    bool before_last_write() const { return is_busy || tail == 2; }
    // Its last word is not worked out yet: without a slot it does nothing.
    bool fetches() const { return is_busy; }
    // A clock without a blit; and whether that would change the busy flag.
    void rest() { after = false; }
    bool lingers() const { return after; }
    // So many clocks at least until its last word is worked out.
    int clocks_left() const {
        if (!is_busy) return 0;
        if (debt) return credit;
        const int rows = registers.height - y;
        return std::max(0, 2 * ((registers.con1 & 1 ? rows : rows * registers.width - x) - 1));
    }
    // The zero flag of DMACONR: no word written so far had a bit set.
    bool zero() const { return zero_shown && (!debt || is_zero); }
    // Everything is through but the last write.
    bool owes_a_word() const { return tail == 1 && last_write(); }

    // Slots of a copy it has had and not used yet. While nobody looks, only who has the bus matters: the words can move later, many at a time.
    // `can_owe`: that is so now, as long as nobody reads what it writes (`will_write`) or writes what it reads (`uses`), or asks for the zero
    // flag (`zero_waits`) or for the last word on the bus. `pay` does the work.
    // Off since it was measured (README, « Speed »): the slots the CPU leaves in a row are too few. RR_CHIPS_OWED_WORDS brings it back.
#ifdef RR_CHIPS_OWED_WORDS
    static constexpr bool OWING = true;
#else
    static constexpr bool OWING = false;
#endif
    bool owes() const { return OWING && debt; }
    bool can_owe(size_t size) {
        if (!is_busy || lead || (registers.con1 & 1) || (!d_full && uses(0x0100))) return false;
        if (area_known != size) find_area(size);
        if (!alone || step >= word_steps) return false;
        if (!debt) credit = slots_left() - 1, ahead = step;
        return credit > 0;
    }
    int may_owe() const { return credit; }
    // The steps of a word, those that take the bus (a bit each), and the one the next slot is for.
    struct Steps {
        unsigned count, on_bus, next;
        // Whether a slot takes the bus.
        bool pass() {
            const bool takes = on_bus >> next & 1;
            next = next + 1 == count ? 0 : next + 1;
            return takes;
        }
    };
    Steps steps_ahead() const { return {word_steps, bus_steps, ahead}; }
    void owe(int slots, const Steps &then) { debt += static_cast<uint32_t>(slots), credit -= slots, ahead = static_cast<uint8_t>(then.next); }
    bool zero_waits() const { return debt && is_zero; }
    bool will_write(uint32_t from, uint32_t to) const { return from < area[3].to && to > area[3].from; }
    bool will_use(uint32_t from, uint32_t to) const {
        return std::any_of(std::begin(area), std::end(area), [=](const Area &some) { return from < some.to && to > some.from; });
    }
    // The number of the present areas.
    uint32_t area_number() const { return areas; }
    void pay(ChipRam ram);
    // The last word it had on the bus.
    uint16_t last_word() const { return on_bus; }

    bool fits() const;          // fits.cpp
    // One colour clock. `granted`: the bus is free and nobody is before the Blitter.
    Slot slot(ChipRam ram, bool granted);

private:
    bool is_running = false, is_busy = false, is_zero = false;
    bool after = false;         // Alice's: the clock after the last word is still busy
    bool zero_shown = false;    // the zero flag as DMACONR shows it, a clock later
    uint8_t step = 0;
    uint8_t lead = 0;           // free slots a blit loses before its first one
    uint8_t tail = 0;           // slots left after the last word: one idle, then the last word written
    RR_HOLE(1);
    uint16_t x = 0, y = 0;
    uint16_t a_new = 0, a_old = 0, b_new = 0, b_old = 0, b_hold = 0, c_hold = 0, d_hold = 0;
    // Where a channel still reads or writes: nowhere, or from `from` up to `to`, with some to spare.
    struct Area {
        uint32_t from, to;
    };
    uint16_t on_bus = 0;
    RR_HOLE(2);
    // The slots not used yet, how many more there may be, the step after them, and the steps of a word with those that take the bus.
    uint32_t debt = 0;
    int credit = 0;
    uint8_t ahead = 0, word_steps = 0, bus_steps = 0;
    RR_HOLE(1);
    Area area[4]{};
    size_t area_known = 0;      // for chip RAM of this size; 0: not
    bool alone = false;         // the areas lie inside it
    RR_HOLE(3);
    uint32_t areas = 0;
    bool d_full = false, carry = false, negative = false, dot_done = false;
    RR_HOLE(4);

    bool uses(uint16_t channel) const { return registers.con0 & channel; }
    bool last_write() const;
    int slots_left() const { return (registers.width - x + (registers.height - y - 1) * registers.width) * word_steps - step; }
    void find_area(size_t size);
    void pay_words(ChipRam ram, uint32_t count);
    bool passes_without_bus() const;
    Slot fetch(ChipRam ram, int channel);
    void advance(int channel, bool line_end);
    Slot copy_slot(ChipRam ram);
    void combine();
    Slot store(ChipRam ram);
    Slot tail_slot(ChipRam ram);
    Slot line_slot(ChipRam ram);
    void dot();
    void next_dot();
    void horizontal(bool right);
    void vertical(bool down);
};

static_assert(ALL_NAMED<Blitter>);

}  // namespace rr_chips
