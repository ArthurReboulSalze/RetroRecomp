// Checks of akiko.cpp without an Amiga: the identifier, the converter, the memory of the saves driven line by line as an I2C master does,
// and the drive with its tray empty (tests/test_amiga_cd32_machine.py builds and runs it). Original Retro-Recomp code, MIT.
#include "akiko.h"

#include <cstdio>
#include <cstring>
#include <vector>

using namespace rr_cd32;

static int failures = 0;
static void check(bool passed, const char *what) { if (!passed) { std::printf("FAILED %s\n", what); failures++; } }

static constexpr int64_t CLOCK = 28375160, LINE = 1816;
static constexpr uint32_t B = Akiko::BASE;

struct Bench {
    std::vector<uint8_t> ram = std::vector<uint8_t>(0x200000);
    Akiko akiko{CLOCK, LINE, {this, [](void *s, uint32_t a) { return static_cast<Bench *>(s)->ram[a]; },
                              [](void *s, uint32_t a, uint8_t v) { static_cast<Bench *>(s)->ram[a] = v; }}};
    int64_t now = 0;
    void lines(int n) { while (n--) akiko.advance(now += LINE); }

    // The I2C master: SCL is bit 7, SDA bit 6, both outputs only while driven low, as the open drain of the real lines.
    void bus(bool scl, bool sda) { now += 100; akiko.write(B + 0x30, 4, (uint32_t)((scl ? 0 : 0x80) | (sda ? 0 : 0x40)) << 8, now); }
    bool sda() { return akiko.read(B + 0x30, 1, now) & 0x40; }
    void start() { bus(true, true); bus(true, false); bus(false, false); }
    void again() { bus(false, true); start(); }
    void stop() { bus(false, false); bus(true, false); bus(true, true); }
    bool put(uint8_t byte) {
        for (int bit = 7; bit >= 0; bit--) { bus(false, byte >> bit & 1); bus(true, byte >> bit & 1); bus(false, byte >> bit & 1); }
        bus(false, true); bus(true, true);
        const bool taken = !sda();
        bus(false, true);
        return taken;
    }
    uint8_t get(bool more) {
        uint8_t byte = 0;
        for (int bit = 0; bit < 8; bit++) { bus(false, true); bus(true, true); byte = (uint8_t)(byte << 1 | sda()); bus(false, true); }
        bus(false, !more); bus(true, !more); bus(false, !more); bus(false, true);
        return byte;
    }
};

static void identifier() {
    Bench b;
    check(b.akiko.read(B, 4, 0) == 0xC0CACAFE, "the identifier");
    check(b.akiko.read(B + 2, 2, 0) == 0xCAFE, "its low word, the one graphics.library looks for");
    check(b.akiko.read(B + 0x40, 4, 0) == 0xC0CACAFE, "the registers repeat every 64 bytes");
}

static void converter() {
    Bench b;
    uint8_t pixels[32];
    for (int round = 0; round < 3; round++) {
        for (int i = 0; i < 32; i++) pixels[i] = (uint8_t)(i * 37 + round * 91 + 5);
        for (int i = 0; i < 8; i++)
            b.akiko.write(B + 0x38, 4, (uint32_t)pixels[4 * i] << 24 | (uint32_t)pixels[4 * i + 1] << 16 | (uint32_t)pixels[4 * i + 2] << 8 | pixels[4 * i + 3], 0);
        uint32_t want[8] = {};
        for (int plane = 0; plane < 8; plane++)
            for (int i = 0; i < 32; i++) want[plane] |= (uint32_t)(pixels[i] >> plane & 1) << (31 - i);
        check(b.akiko.read(B + 0x38, 4, 0, false) == want[0], "a look does not end the conversion");
        for (int plane = 0; plane < 8; plane++) check(b.akiko.read(B + 0x38, 4, 0) == want[plane], "a bitplane");
    }
}

static void saves() {
    Bench b;
    b.start();
    check(b.put(0xA2) && b.put(0x1E), "device and address taken");              // address 0x11E: two bytes before a page's end
    for (uint8_t v : {0x11, 0x22, 0x33}) check(b.put(v), "a byte taken");
    b.stop();
    check(b.akiko.eeprom.changed() && b.akiko.eeprom.image()[0x11E] == 0x11, "a write accepted is already in what is kept");
    b.start();
    check(!b.put(0xA2), "no answer while it writes");
    b.stop();
    b.lines((int)(CLOCK / 200 / LINE) + 2);
    b.start();
    check(b.put(0xA2) && b.put(0x1E), "it answers after 5 ms");
    b.again();
    check(b.put(0xA3), "a read");
    check(b.get(true) == 0x11 && b.get(true) == 0x22 && b.get(false) == 0x00, "two bytes, then the next page untouched");
    b.stop();
    const auto image = b.akiko.eeprom.image();
    check(image[0x110] == 0x33, "a write past the page's end goes on at its start");
    b.start();
    check(!b.put(0xB2), "another device's address is not answered");
    b.stop();
    b.akiko.reset(false);
    check(b.akiko.eeprom.image() == image, "a reset keeps the saves");
    Eeprom other(CLOCK);
    other.load(image.data());
    check(!other.changed() && other.image() == image, "loaded from a file");
}

static void drive() {
    Bench b;
    // By the CPU: who are you?
    b.akiko.write(B + 0x08, 1, 0x20, b.now);
    check(!b.akiko.irq(), "nothing asked, no interrupt");
    b.akiko.write(B + 0x28, 1, 0x17, b.now);
    b.akiko.write(B + 0x28, 1, 0xE8, b.now);
    check(!b.akiko.irq(), "no answer before a line has passed");
    b.lines(1);
    check(b.akiko.irq(), "the answer interrupts");
    uint8_t answer[21], sum = 0;
    for (uint8_t &v : answer) { v = (uint8_t)b.akiko.read(B + 0x28, 1, b.now); sum = (uint8_t)(sum + v); }
    check(answer[0] == 0x17 && answer[1] == 0 && !std::memcmp(answer + 2, "CHINON", 6) && sum == 0xFF, "the drive's name, the door open");
    check(!b.akiko.irq(), "the answer read, no interrupt");
    // By itself, through the rings at $10000: stop, a wrong checksum, read a sector.
    static const uint8_t commands[] = {0x21, 0x00, 0xDE, 0x31, 0x00, 0x00, 0x44, 0, 2, 0, 0, 2, 1, 0x80, 0, 0, 0, 0, 0x36};
    b.akiko.write(B + 0x14, 4, 0x10000, b.now);
    std::memcpy(&b.ram[0x10200], commands, sizeof commands);
    b.akiko.write(B + 0x24, 4, 0x60000000, b.now);
    b.akiko.write(B + 0x1F, 1, 9, b.now);
    b.akiko.write(B + 0x1D, 1, sizeof commands, b.now);
    b.lines(60);
    static const uint8_t answers[] = {0x21, 0xF9, 0xE5, 0x35, 0x89, 0x41, 0x44, 0x01, 0xBA};
    check(!std::memcmp(&b.ram[0x10000], answers, sizeof answers), "no disc, a bad packet, no disc");
    check((b.akiko.read(B + 0x04, 4, b.now) & 0x18000000) == 0x18000000, "both rings came to their end");
    b.akiko.reset(false);
    check(!b.akiko.irq() && b.akiko.read(B + 0x24, 4, b.now) == 0, "a reset");
}

int main() {
    identifier();
    converter();
    saves();
    drive();
    std::printf(failures ? "%d checks failed\n" : "passed\n", failures);
    return failures ? 1 : 0;
}
