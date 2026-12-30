// The CIAs, the keyboard and the ports, against the published rules (MIT). The comparisons with vAmiga are check/cia.cpp and check/cias.cpp.
#include "test.h"

#include "../src/cia.h"
#include "../src/keyboard.h"
#include "../src/ports.h"

using namespace rr_chips;

namespace {

// How often the interrupt line went down.
int ticks(Cia &cia, int count) {
    int fell = 0;
    while (count--) fell += cia.tick();
    return fell;
}

// The tick, from 0, in which the line goes down; -1 for never.
int next_interrupt(Cia &cia, int most) {
    for (int n = 0; n < most; n++)
        if (cia.tick()) return n;
    return -1;
}

// Timer A with `latch`, its interrupt allowed, started by `control`.
Cia timer(uint16_t latch, uint8_t control) {
    Cia cia;
    cia.write(13, 0x81);
    cia.write(4, static_cast<uint8_t>(latch)), cia.write(5, static_cast<uint8_t>(latch >> 8));
    ticks(cia, 4);
    cia.write(14, control);
    return cia;
}

void set_events(Cia &cia, uint32_t value) {
    for (int reg = 10; reg >= 8; reg--) cia.write(static_cast<uint8_t>(reg), static_cast<uint8_t>(value >> (reg - 8) * 8)), cia.tick();
}

struct Desk {
    Keyboard keyboard;
    Cia cia;

    explicit Desk(bool awake) : keyboard(awake) { cia.write(13, 0x88); }
    // Runs until the CIA has a byte: the key code in it, or -1.
    int received(int clocks) {
        for (int clock = 0; clock < clocks; clock++) {
            if (clock % 5 == 0) cia.tick();
            if (const int bit = keyboard.clock(cia.holds_serial_line()); bit >= 0) cia.serial_bit(bit);
            if ((cia.look(13) & 0x88) == 0x88) {
                cia.read(13);
                ticks(cia, 3);
                const uint8_t byte = cia.read(12);
                return static_cast<uint8_t>(~(byte >> 1 | byte << 7));
            }
        }
        return -1;
    }
    void answer() {
        for (const uint8_t control : {0x40, 0x00}) cia.write(14, control), received(300);
    }
};

}  // namespace

TEST(cia_timer_runs_out_every_latch_plus_one_ticks) {
    Cia cia = timer(709, 0x01);
    next_interrupt(cia, 1000);
    for (int n = 0; n < 5; n++) {
        cia.read(13);
        SAME(next_interrupt(cia, 1000), 709);
    }
}

TEST(cia_single_run_stops_by_itself) {
    Cia cia = timer(20, 0x09);
    SAME(ticks(cia, 1000), 1);
    SAME(cia.look(14) & 1, 0);
    SAME(cia.look(4), 20);
    SAME(cia.look(5), 0);
}

TEST(cia_timer_b_counts_timer_a) {
    Cia cia = timer(9, 0x01);
    cia.write(13, 0x03), cia.write(13, 0x82);
    cia.write(6, 4), cia.write(7, 0), cia.write(15, 0x41);
    const int first = next_interrupt(cia, 1000);
    CHECK(first >= 0 && first <= 60);
    cia.read(13);
    SAME(next_interrupt(cia, 1000), 49);
}

TEST(cia_masked_source_is_seen_but_does_not_interrupt_and_a_read_clears_it) {
    Cia cia = timer(20, 0x09);
    cia.write(13, 0x01);
    SAME(ticks(cia, 100), 0);
    SAME(cia.read(13), 0x01);
    ticks(cia, 3);
    SAME(cia.read(13), 0x00);
}

TEST(cia_event_counter_holds_still_while_it_is_read_and_wakes_the_alarm) {
    Cia cia(true);
    cia.write(13, 0x84);
    set_events(cia, 0x0123fe);
    cia.write(15, 0x80);
    set_events(cia, 0x012401);
    cia.write(15, 0);
    for (int line = 1; line <= 5; line++) {
        cia.count_event();
        SAME(ticks(cia, 45), line == 3);
        if (line == 1) SAME(cia.read(10), 0x01);        // from here on the number is held
    }
    SAME(cia.read(9), 0x23);
    SAME(cia.read(8), 0xff);
    SAME(cia.read(9), 0x24);
    SAME(cia.read(8), 0x03);
}

TEST(cia_port_pins_are_the_register_where_it_drives_and_the_outside_elsewhere) {
    Cia cia;
    cia.outside[0] = 0x7f;      // the fire button of the second port
    cia.write(2, 0x03), cia.write(0, 0x02);
    SAME(cia.read(0), 0x7e);
}

TEST(keyboard_keys_wait_for_the_answer_to_the_one_before) {
    Desk desk(true);
    desk.keyboard.key(0x45, true), desk.keyboard.key(0x45, false);
    SAME(desk.received(2000), 0x45);
    SAME(desk.received(100000), -1);
    desk.answer();
    SAME(desk.received(2000), 0xc5);
}

TEST(keyboard_key_nobody_answered_comes_again) {
    Desk desk(true);
    desk.keyboard.key(0x20, true);
    SAME(desk.received(2000), 0x20);
    // Eight single bits, 143 milliseconds apart, make a byte of ones.
    SAME(desk.received(4100000), 0xff);
    for (const int code : {0xf9, 0x20}) {
        desk.answer();
        SAME(desk.received(2000), code);
    }
    desk.answer();
    SAME(desk.received(10000), -1);
}

// Brian the Lion answers with two short pulses, 93 microseconds apart: the next code is on its way when the second one comes, and a bit of it is lost.
TEST(keyboard_answered_twice_loses_no_code) {
    for (const bool like_vamiga : {false, true}) {
        Desk desk(true);
        for (const uint8_t key : {0x45, 0x20, 0x33}) desk.keyboard.key(key, true);
        desk.keyboard.like_vamiga = like_vamiga;
        SAME(desk.received(2000), 0x45);
        SAME(desk.received(100), -1);
        for (const int clocks : {25, 330, 20}) {
            desk.cia.write(14, clocks == 330 ? 0x00 : 0x40);
            SAME(desk.received(clocks), -1);
        }
        desk.cia.write(14, 0x00);
        // vAmiga takes the second pulse for the answer to the code it cuts, which is then lost.
        SAME(desk.received(2000), like_vamiga ? 0x33 : 0x20);
    }
}

// The byte is there with its last bit, 20 microseconds before the keyboard has done with it.
TEST(keyboard_answered_at_once_goes_on) {
    Desk desk(true);
    desk.keyboard.key(0x45, true), desk.keyboard.key(0x20, true);
    SAME(desk.received(2000), 0x45);
    desk.cia.write(14, 0x40), desk.received(10), desk.cia.write(14, 0x00);
    SAME(desk.received(2000), 0x20);
}

// Super Stardust answers more than once: a key goes down while the keyboard, idle, gets an answer it did not wait for.
TEST(keyboard_key_pressed_during_an_idle_answer_waits_for_its_end) {
    for (const bool like_vamiga : {false, true}) {
        Desk desk(true);
        desk.keyboard.like_vamiga = like_vamiga;
        desk.keyboard.key(0x45, true);
        SAME(desk.received(2000), 0x45);
        SAME(desk.received(100), -1);
        desk.answer();
        desk.cia.write(14, 0x40);
        SAME(desk.received(50), -1);
        desk.keyboard.key(0x01, true);
        SAME(desk.received(600), -1);
        desk.cia.write(14, 0x00);
        // vAmiga sends it at once, to a line nobody listens to, and takes the end of the answer for the answer to it.
        SAME(desk.received(20000), like_vamiga ? -1 : 0x01);
        desk.keyboard.key(0x20, true);
        SAME(desk.received(2000), like_vamiga ? 0x20 : -1);
    }
}

TEST(keyboard_made_like_vamiga_with_ten_keys_waiting_loses_the_next) {
    Desk desk(true);
    for (uint8_t key = 0; key < 10; key++) desk.keyboard.key(key, true);
    desk.keyboard.like_vamiga = true;
    for (uint8_t key = 10; key < 30; key++) desk.keyboard.key(key, true);
    for (int code = 0; code < 10; code++) {
        SAME(desk.received(2000), code);
        desk.answer();
    }
    SAME(desk.received(10000), -1);
}

TEST(keyboard_start_reports_the_keys_held) {
    Desk desk(false);
    desk.keyboard.key(0x64, true);
    SAME(desk.received(8000000), 0xff);
    for (const int code : {0xfd, 0x64, 0xfe}) {
        desk.answer();
        SAME(desk.received(2000), code);
    }
}

TEST(keyboard_caps_lock_has_a_light_and_three_keys_reset) {
    Desk desk(true);
    for (const int code : {0x62, 0xe2}) {
        desk.keyboard.key(0x62, true), desk.keyboard.key(0x62, false);
        SAME(desk.keyboard.caps_light(), code == 0x62);
        SAME(desk.received(2000), code);
        desk.answer();
    }
    for (const uint8_t key : {0x63, 0x66, 0x67}) {
        CHECK(!desk.keyboard.resets());
        desk.keyboard.key(key, true);
    }
    CHECK(desk.keyboard.resets());
}

TEST(ports_sticks_and_mice) {
    RrPort port{};
    // The published test: right is bit 1, left bit 9, down bit 1 xor bit 0, up bit 9 xor bit 8.
    for (uint8_t held = 0; held < 16; held++) {
        stick(port, held);
        const int read = position(port);
        SAME(read >> 1 & 1, (held & HELD_RIGHT) != 0);
        SAME(read >> 9 & 1, (held & HELD_LEFT) != 0);
        SAME((read >> 1 ^ read) & 1, (held & HELD_DOWN) != 0);
        SAME((read >> 9 ^ read >> 8) & 1, (held & HELD_UP) != 0);
    }
    stick(port, 0);
    preset(port, 0xffff);
    SAME(position(port), 0xfcfc);
    mouse(port, 5, -1);
    SAME(position(port), 0xfb01);
}

TEST(ports_the_cd32_pad_gives_its_buttons_one_by_one) {
    for (int held = 0; held < 128; held++) {
        Pad pad;
        pad.there = true, pad.held = static_cast<uint8_t>(held);
        pad.lines(false, false, false);
        SAME(pad.pin6_low(), (held & Pad::RED) != 0);
        SAME(pad.pin9_low(), (held & Pad::BLUE) != 0);
        pad.lines(true, false, false);
        pad.held = static_cast<uint8_t>(~held & 127);           // too late: they are caught
        for (int n = 0; n < 12; n++) {
            SAME(pad.pin9_low(), n < 7 ? (held >> n & 1) : n > 7);
            CHECK(!pad.pin6_low());
            pad.lines(true, true, false);
            pad.lines(true, false, false);
        }
        pad.lines(false, false, false);
        SAME(pad.pin9_low(), !(held & Pad::BLUE));
    }
}
