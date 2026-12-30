// The disk: the drive df0 and Paula's disk controller (DSKLEN, DSKBYTR, DSKSYNC and the two interrupts).
//
// Original code (MIT), from the published hardware description. The mechanics' times (the motor's, the head's) and what the description leaves
// open were settled by observing vAmiga's from outside. The tracks are the caller's (RrDisk), so that a copy of `Disk` and of them is a snapshot.
//
// The disk turns by the clock alone: where it stands is worked out when somebody asks. While it turns under a selected head, or a transfer
// is on, there is something to do every 56 colour clocks, at `next`; else never, and a drive nobody uses costs nothing.
#pragma once
#include "bus.h"
#include "rr_amiga_chipset.h"

#include <cstdint>

namespace rr_chips {

class Disk {
public:
    // INTREQ's bits: the end of a transfer, and the sync word found.
    static constexpr uint16_t BLOCK_DONE = 0x0002, SYNC_FOUND = 0x1000;
    // Colour clocks of a byte on a standard track, and of a revolution: 300 a minute.
    static constexpr uint32_t BYTE_CLOCKS = 56, REVOLUTION = RR_TRACK_BYTES * BYTE_CLOCKS;

    // What a byte brings: interrupts, and the index pulse.
    struct News {
        uint16_t interrupts = 0;
        bool index = false;
    };

    // The clock of the next byte.
    uint64_t next = UINT64_MAX;
    // A game wrote on the disk since the caller last set this to false.
    bool written = false;
    // What vAmiga does and a disk does not, for comparisons with it only: it stands still while the drive is not selected or a transfer to it
    // has no word yet, and jumps over what is written at the transfer's end; and once a transfer runs no sync word moves its words any more.
    bool like_vamiga = false;

    // A disk goes in, or comes out.
    void insert(uint64_t now, const RrDisk *disk, bool there, bool read_only);
    // CIA B's port B as its pins are now, and what the drive answers: bits 2 to 5 of CIA A's port A, the others 1.
    void control(uint64_t now, const RrDisk *disk, uint8_t pins);
    uint8_t status(uint64_t now) const;

    // The byte due at `next`. `words_align`: ADKCON's WORDSYNC.
    News byte(RrDisk *disk, bool words_align);
    // Writes to the registers. DSKLEN's returns interrupts.
    uint16_t write_length(uint64_t now, const RrDisk *disk, uint16_t value, bool words_align);
    void write_sync(uint16_t value) { sync = value; }
    // DSKBYTR. `dma`: DMACON lets the disk have its slots.
    uint16_t read_byte(uint64_t now, const RrDisk *disk, bool dma);

    // The slots of the bus the controller wants now, whether they are writes to RAM, and the word for the first of them; then what one brought.
    uint8_t slots() const;
    bool to_ram() const { return state != State::Write; }
    uint16_t word() const { return fifo[0]; }
    uint16_t slot_done(uint64_t now, RrDisk *disk, uint16_t value);

    bool motor_is_on() const { return motor; }
    bool is_busy() const { return state != State::Off; }
    // Words pass between the disk and the program: it reads (once the sync word was found, from a disk that is in), or it writes.
    bool is_read() const { return state == State::Read && selected && in; }
    bool is_written() const { return state == State::Write; }
    int head_at() const { return cylinder; }
    int head_side() const { return side; }
    // Whether this one, which comes from outside, may be run in the place of `now`, with these tracks and as many slots of the bus asked for: fits.cpp.
    bool fits(const Disk &now, const RrDisk *disk, uint8_t wanted) const;

private:
    enum class State : uint8_t { Off, Wait, Read, Write };

    // ---- the drive
    bool in = false, is_protected = false;
    bool motor = false, selected = false;
    bool changed = true;                // the disk came out, and the head has not moved over another one yet
    uint8_t cylinder = 0, side = 0, lines = 0xff;
    RR_HOLE(6);
    uint64_t motor_done = 0;            // when the motor's speed is what it was switched to
    uint64_t rested = 0, settled = 0;   // when the head can move again after a step, and when it can read
    uint64_t start = 0;                 // while the disk turns: when its index last passed
    uint32_t angle = 0;                 // while it does not: how far from the index it stands, in clocks
    uint32_t at = 0;                    // the byte under the head
    // ---- the controller
    State state = State::Off;
    uint8_t filled = 0, bits = 0;       // words in the buffer, and bits of the next
    bool half = false;                  // the first byte of the buffer's first word is written
    bool ready = false;                 // DSKBYTR has a byte nobody read
    uint8_t last = 0;
    uint16_t length = 0, left = 0;      // DSKLEN, and the words still to come
    uint16_t sync = 0, shift = 0;
    uint16_t fifo[3]{};
    RR_HOLE(4);
    uint64_t equal_until = 0;
    uint64_t idle = 0;                  // while there is no `next`: up to when the controller's bytes are known

    bool turns() const { return motor && (selected || !like_vamiga); }
    bool passes() const { return motor && selected; }
    int track() const { return 2 * cylinder + side; }
    static uint64_t grid(uint64_t now);
    uint32_t track_length(const RrDisk *disk) const { return in ? disk->length[track()] : uint32_t{RR_TRACK_BYTES}; }
    uint8_t under_head(uint64_t now, const RrDisk *disk) const;
    void turn(uint64_t now, bool on);
    void step(uint64_t now, bool outwards);
    void aim(uint64_t now, const RrDisk *disk);
    void catch_up(uint64_t now, const RrDisk *disk);
    uint16_t hear(uint64_t now, uint8_t byte, bool words_align);
    void put(RrDisk *disk, uint32_t place, uint8_t byte);
    uint8_t take_byte();
    void drop_word();
};

static_assert(ALL_NAMED<Disk>);

}  // namespace rr_chips
