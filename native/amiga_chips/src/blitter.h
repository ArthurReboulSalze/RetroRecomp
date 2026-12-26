// The Blitter of the Amiga's Agnus (OCS/ECS), one bus slot at a time.
//
// Original code (MIT), written from the published description of the hardware: the registers, the channel sequences, the shifter,
// the 256 logic functions, area fill and line mode. It is not a port of an emulator. Where the documents leave a choice open, the
// choice was made by observing vAmiga's Blitter from outside (its registers in, its bus accesses out).
//
// The owner of the bus calls `slot` once per colour clock the blit is running, and says whether the Blitter may have the bus.
#pragma once
#include "chip_ram.h"
#include "rr_amiga_chipset.h"

namespace rr_chips {

struct Slot {
    uint32_t kind;          // RR_BLIT_WAITING and the others of the C interface
    uint32_t address;
    uint16_t data;
};

// The whole state of a blit under way: a plain value, so that a copy of it is a snapshot.
class Blitter {
public:
    RrBlitRegisters registers{};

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
    // The busy flag of DMACONR, which falls before the last word is written.
    bool busy() const { return is_busy; }
    // What a WAIT of the Copper sees: the busy flag, a slot later.
    bool busy_for_copper() const { return is_busy || tail == 2; }
    // The zero flag of DMACONR: no word written so far had a bit set.
    bool zero() const { return zero_shown; }
    // Everything is through but the last write.
    bool owes_a_word() const { return tail == 1 && last_write(); }

    // One colour clock. `granted`: the bus is free and nobody is before the Blitter.
    Slot slot(ChipRam ram, bool granted);

private:
    bool is_running = false, is_busy = false, is_zero = false;
    bool zero_shown = false;    // the zero flag as DMACONR shows it, a clock later
    uint8_t step = 0;
    uint8_t lead = 0;           // free slots a blit loses before its first one
    uint8_t tail = 0;           // slots left after the last word: one idle, then the last word written
    uint16_t x = 0, y = 0;
    uint16_t a_new = 0, a_old = 0, b_new = 0, b_old = 0, b_hold = 0, c_hold = 0, d_hold = 0;
    bool d_full = false, carry = false, negative = false, dot_done = false;

    bool uses(uint16_t channel) const { return registers.con0 & channel; }
    bool last_write() const;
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

}  // namespace rr_chips
