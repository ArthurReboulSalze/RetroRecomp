// The two CIAs (MOS 8520): two timers, the 24-bit event counter, the serial port, interrupts and the ports.
//
// Original code (MIT), written from the published descriptions of the chip and of its cousin the 6526 (the timers' pipelines: counting
// begins and ends some ticks after the register says so), and settled by observing vAmiga's CIAs from outside.
//
// `tick` is one tick of the E clock: five colour clocks. A CPU access comes after the tick it belongs to.
#pragma once
#include "bus.h"

#include <algorithm>
#include <cstdint>

namespace rr_chips {

class Cia {
public:
    // The pins of ports A and B, driven from outside; a pin nobody drives is high.
    uint8_t outside[2]{0xff, 0xff};
    // Pin 6 of port A is what is outside, even when the program drives it, as vAmiga has it with a mouse there: for comparisons with it only.
    bool like_vamiga = false;
    uint8_t unused{};           // see bus.h, ALL_NAMED

    // CIA A, or the second one, CIA B, which differs in how long its event counter takes.
    explicit Cia(bool second = false) : settling(second ? 43 : 20) {}

    // One tick of the E clock. True when the interrupt line goes down in it.
    bool tick();
    // How many ticks from now on do nothing but count, and those ticks at once.
    uint32_t quiet_ticks() const {
        if (coming[0] | coming[1] | serial_coming | sent | icr_read | waits || told != line) return 0;
        return std::min(a.quiet_ticks(!(a.control & 0x20)), b.quiet_ticks(!(b.control & 0x60)));
    }
    void pass(uint32_t ticks) {
        events.settles = static_cast<uint8_t>(events.settles > ticks ? events.settles - ticks : 0);
        a.pass(ticks), b.pass(ticks);
    }
    // A read or a write of register 0 to 15, in the tick that has just passed.
    uint8_t read(uint8_t reg);
    void write(uint8_t reg, uint8_t value);
    // What a read would give, without its effects.
    uint8_t look(uint8_t reg) const;
    // The interrupt line is down.
    bool interrupts() const { return line; }
    // The program drives this pin of port A high.
    bool drives_high(int pin) const { return port[0] & direction[0] & 1 << pin; }
    // The pins of port A or B (0 or 1).
    uint8_t pins(int number) const;
    // The serial line is held low by the CIA: how a program tells the keyboard that it took a key.
    bool holds_serial_line() const { return a.control & 0x40; }
    // A pulse on the event counter's pin: CIA A counts frames, CIA B lines.
    void count_event();
    // vAmiga's RESET leaves the event counter at 0 and running; when the power comes on it stands at $010000.
    void count_from_zero() { events = Events{}, events.counter = 0, events.stopped = events.matching = false; }
    // A falling edge on the FLAG pin (CIA B: the disk's index).
    void flag() { coming[1] |= 0x10; }
    // The CNT line rises with a bit on the serial line (the keyboard's clock and data).
    void serial_bit(bool bit);
    // Whether this one, which comes from outside, may be run in the place of `now`: fits.cpp.
    bool fits(const Cia &now) const;

private:
    struct Timer {
        uint16_t counter = 0xffff, latch = 0xffff;
        uint8_t control = 0;
        uint8_t count = 0;      // the count signal of this tick (bit 3) and of the ones to come (2 to 0)
        uint8_t load = 0;       // the counter was loaded in the last tick (bit 2), is loaded in this one (bit 1), or in the next (bit 0)
        uint8_t single = 0;     // the control register asked for a single run, one tick ago (bit 1) or now (bit 0)
        // High from the start, over at every underflow. The pin follows it at writes to the control register only, and turns by itself in between.
        bool toggled = false;
        bool pin = false;       // the port B pin: a pulse of one tick, or a level that turns
        bool falls = false;
        uint8_t unused{};

        bool tick(bool counts_clock);       // true when the counter runs out
        uint32_t quiet_ticks(bool counts_clock) const {
            if (load || falls || single != (control & 8 ? 3 : 0)) return 0;
            if (!(counts_clock && (control & 1))) return count ? 0 : UINT32_MAX;
            return count == 15 && counter ? counter - 1u : 0;
        }
        void pass(uint32_t ticks) {
            if (count) counter = static_cast<uint16_t>(counter - ticks);
        }
        void write_low(uint8_t value);
        bool write_high(uint8_t value, bool counts_clock);
        void run(bool counts_clock);
        void write_control(uint8_t value, bool counts_clock);
        void count_two(bool counts_clock) { count = counts_clock ? count | 3 : count & ~3; }
    };
    // The event counter ("time of day"): 24 bits, one more at every pulse of its pin.
    struct Events {
        uint32_t counter = 0x010000, alarm = 0;
        uint32_t held = 0;      // reading the high byte holds what is read until the low byte is
        uint32_t before = 0;    // what programs read until the last pulse has worked its way through, and the ticks still to go
        uint8_t settles = 0;
        bool is_held = false, stopped = true, matching = true;
    };

    Timer a, b;
    Events events;
    uint8_t settling;           // ticks a pulse on the event counter's pin takes until programs read the new count
    uint8_t mask = 0, pending = 0;
    bool line = false;          // the interrupt line is pulled down
    bool told = false;
    bool marked = false;        // bit 7 of ICR, which stays a tick longer than the line
    uint8_t icr_read = 0, seen = 0;     // ICR was read: the line goes up, and then the bits read go
    uint8_t coming[2]{};        // sources from outside, whose line follows a tick after their bit: in this tick, and in the next
    uint8_t serial_coming = 0;
    uint8_t port[2]{}, direction[2]{};  // port registers A and B
    uint8_t serial = 0, shift = 0, bits = 0;
    // Sending: a byte waits (2: written in this tick), the turns of the clock line left, and the ticks until the interrupt.
    uint8_t waits = 0, turns = 0, sent = 0;
    [[maybe_unused]] uint8_t unused_too[3]{};

    void send(bool turn);
    void check_alarm();
};

static_assert(ALL_NAMED<Cia>);

}  // namespace rr_chips
