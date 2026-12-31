// Paula (OCS/ECS): the four sound channels, the interrupts and the mouse and joystick buttons read through POTGOR.
//
// Original code (MIT), written from the published hardware description: each channel is the state diagram printed there, with its
// own names for the states. What it leaves open (delays, above all) was settled by observing vAmiga's Paula from outside.
//
// `clock` moves Paula by one colour clock, right after Agnus's; a CPU write comes after the `clock` it belongs to.
#pragma once
#include "bus.h"

#include <algorithm>
#include <cstdint>

namespace rr_chips {

// What Agnus must know after a clock: a bit per channel.
struct Requests {
    uint8_t words = 0;          // a word is wanted
    uint8_t restarts = 0;       // the channel's pointer goes back to AUDxLC
};

class Paula {
public:
    uint16_t adkcon = 0, intreq = 0, intena = 0;
    // Buttons held, as POTGOR's data bits (8, 10, 12, 14).
    uint16_t buttons = 0;
    // POTGO as last written: which of those lines a program drives, and how.
    uint16_t pot_pins() const { return potgo; }
    // The paddles' counters, POT0DAT's low and high byte and POT1DAT's: with nothing on their pins they count lines for ever.
    uint8_t pot[4]{};
    // The buttons' lines cannot be driven low, as vAmiga has it with a mouse or a stick there: for comparisons with it only.
    bool like_vamiga = false;
    // An Amiga 1200's, whose CPU acts on the level at once, without the 68000's delay; there its own write to INTENA counts from the next clock,
    // as observed on vAmiga.
    bool prompt = false;

    // One colour clock. `h`: Agnus's; `reg` and `value`: what is on the register bus (a DMA word, or a Copper MOVE);
    // `raised`: interrupts the other chips ask for in this clock, as INTREQ bits.
    Requests clock(uint16_t h, uint16_t reg, uint16_t value, uint16_t raised) {
        // Most clocks: nobody has anything for her, and no byte is over.
        if (reg == NO_REGISTER && !(raised | held | coming | waiting) && h && now + 1 != soonest && now + 1 != serial_over && settled()) {
            now++;
            return {};
        }
        return work(h, reg, value, raised);
    }
    // Whether a register on the bus is anything to her.
    static bool hears(uint16_t reg) { return reg >= 0x030 && reg <= 0x0df && (reg >= 0x0a0 || reg <= 0x034 || reg == 0x096 || (reg >= 0x09a && reg <= 0x09e)); }
    // How many clocks from now on nothing happens in, when nobody has anything for her and the CIAs' lines (`raised`) stay as they are;
    // and those clocks at once. The first clock of a line is never among them: that is the caller's.
    uint64_t quiet_clocks(uint16_t raised) const {
        if (coming | waiting || raised != held || (raised & ~intreq) || !settled()) return 0;
        return std::min(soonest, serial_over ? serial_over : UINT64_MAX) - now - 1;
    }
    void pass(uint32_t clocks) { now += clocks; }
    // A CPU write, in the clock that has just passed.
    Requests write(uint16_t reg, uint16_t value);
    // The level 2 and 6 lines as they are from this very clock on (INTREQ's bits): another board's, which the CPU just reached.
    void hold(uint16_t lines) { held = lines, intreq |= lines; }
    // INTREQR, INTENAR, ADKCONR, POTGOR, POT0DAT and POT1DAT; 0 for what this Paula does not answer.
    uint16_t read(uint16_t reg) const;
    // SERDATR: room for a word, and nothing on its way.
    uint16_t serial() const { return static_cast<uint16_t>(!(serial_next & 0x8000) << 13 | (serial_over == 0) << 12); }
    // The interrupt level on the CPU's pins, 0 to 6.
    int interrupt_level() const { return prompt ? level() : static_cast<int>(levels >> (4 * LEVEL_DELAY) & 7); }
    // In how many clocks from now on a 68000's pins are certain to show the same level: news take three to come there.
    int level_stays() const {
        const uint32_t changes = levels ^ static_cast<uint32_t>(interrupt_level()) * 0x1111;
        return changes & 0x0f00 ? 0 : changes & 0x00f0 ? 1 : changes & 0x000f ? 2 : 3;
    }
    // What a converter gives now: byte times volume, from -8192 to 8128. Channels 0 and 3 are the left side.
    int sound(int n) const { return channel[n].byte * channel[n].loudness; }
    // The channel plays nothing and waits for nothing.
    bool channel_is_idle(int n) const { return channel[n].state == State::Idle; }
    // Whether this one, which comes from outside, may be run in the place of `now`: fits.cpp.
    bool fits(const Paula &now) const;

private:
    static constexpr int LEVEL_DELAY = 3;
    // The states of a channel, by the numbers of the published diagram.
    enum class State : uint8_t {
        Idle = 0,
        FirstWord = 1,          // DMA is on: the first word asked for is thrown away (it only starts the length counter)
        High = 2,               // the high byte of the word is heard
        Low = 3,                // the low byte is
        SecondWord = 5,         // the second word asked for is the first one heard
    };
    struct Channel {
        uint64_t ends;          // the clock at which the byte being heard is over
        uint16_t length, period, volume, data;      // AUDxLEN, AUDxPER, AUDxVOL and AUDxDAT, as written
        uint16_t words_left;    // words still to come before the sample begins again
        uint16_t playing, loudness;                 // the word being heard and the volume it is heard at
        State state;
        bool wants;             // a word is wanted from Agnus
        bool began_again;       // the sample began again: the next word heard raises the interrupt
        int8_t byte;            // what the converter holds, from -128 to 127
        RR_HOLE(6);
    };
    struct Pending {
        uint64_t at;
        uint16_t reg, value;
        uint32_t unused = 0;
    };
    static_assert(ALL_NAMED<Pending>);

    RR_HOLE(2);
    uint64_t now = 0;
    uint64_t soonest = UINT64_MAX;      // the first `ends` of the four to come
    Channel channel[4]{};
    uint16_t on = 0;            // DMACON's sound bits, 0 without its master switch
    uint16_t dmacon = 0;
    uint16_t held = 0;          // the CIAs' lines that are down
    uint16_t coming = 0;        // sound interrupts of the next clock
    uint16_t potgo = 0;
    // The serial port's rate, the word that waits (bit 15: there is one), and when the one on its way is over (0: none is). Nothing is connected,
    // so nothing ever comes.
    uint16_t serial_period = 0, serial_next = 0;
    RR_HOLE(2);
    uint64_t serial_over = 0;
    uint8_t pots_stopped = 0;   // the paddles' counters whose pin has come up since the last start, a bit each
    uint8_t pots_begin = 0;     // the lines the start still takes to empty the capacitors
    RR_HOLE(2);
    uint32_t level_of = 0;      // INTREQ and INTENA when the level was last worked out, and what it was
    uint8_t level_now = 0;
    RR_HOLE(3);
    uint32_t levels = 0;        // the interrupt level of the last clocks, four bits each
    int waiting = 0;
    RR_HOLE(4);
    Pending pending[8]{};

    Requests work(uint16_t h, uint16_t reg, uint16_t value, uint16_t raised);
    // The level on the pins is the one INTREQ and INTENA ask for, and has been for a while.
    bool settled() const { return level_of == (uint32_t{intreq} << 16 | intena) && levels == level_now * 0x11111111u; }
    void write_as(uint16_t reg, uint16_t value, bool by_bus, Requests &out);
    void send();
    void later(uint64_t clocks, uint16_t reg, uint16_t value);
    void apply_pending();
    void count_pots();
    void apply(uint16_t reg, uint16_t value);
    int level() const;
    bool is_on(int n) const { return on >> n & 1; }
    bool shapes_volume(int n) const { return adkcon >> n & 1; }
    bool shapes_period(int n) const { return adkcon >> (n + 4) & 1; }
    bool asks_with_high(int n) const { return !shapes_period(n) || shapes_volume(n); }
    void interrupt(int n, bool late);
    void switch_channels();
    void word(int n, uint16_t value, bool by_bus, Requests &out);
    void count_word(int n, Requests &out);
    void start_word(int n);
    void ask(int n);
    void byte_over(int n);
};

static_assert(ALL_NAMED<Paula>);

}  // namespace rr_chips
