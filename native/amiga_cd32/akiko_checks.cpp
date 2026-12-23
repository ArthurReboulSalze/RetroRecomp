// Checks of akiko.cpp without an Amiga: the identifier, the converter, the memory of the saves driven line by line as an I2C master does,
// the drive with its tray empty, and with an authored disc of data and sound, and what is heard of it (tests/test_amiga_cd32_machine.py builds and runs it). Original Retro-Recomp code, MIT.
#include "akiko.h"

#include <algorithm>
#include <cmath>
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
    b.akiko.reset(false, b.now);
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
    b.akiko.write(B + 0x1F, 1, 9, b.now);
    check(!(b.akiko.read(B + 0x04, 4, b.now) & 0x10000000), "a new end takes the notice away");
    b.lines(4);
    check(b.akiko.read(B + 0x04, 4, b.now) & 0x10000000, "the end where the ring stands is reached at once");
    b.akiko.reset(false, b.now);
    check(!b.akiko.irq() && b.akiko.read(B + 0x24, 4, b.now) == 0, "a reset");
}

// Two tracks: 400 sectors of data, each byte told by its sector, then 300 of sound with a pregap of 150. Sector 390 cannot be read.
struct Authored : Disc {
    std::vector<Track> list{{1, 0, 0, false}, {2, 400, 550, true}};
    const std::vector<Track> &tracks() const override { return list; }
    int32_t sectors() const override { return 700; }
    bool read(int32_t sector, uint8_t *raw) override {
        for (int i = 0; i < RAW; i++) raw[i] = (uint8_t)(sector * 7 + i);
        return sector != 390;
    }
};

struct Loaded : Bench {
    Authored disc;
    uint8_t rx = 0;
    Loaded() {
        akiko.drive.mount(&disc, now);
        akiko.write(B + 0x10, 4, 0x20000, now);
        akiko.write(B + 0x14, 4, 0x10000, now);
        akiko.write(B + 0x24, 1, 0x20, now);                            // the answers go to the ring by themselves
        akiko.write(B + 0x1F, 1, 0xFF, now);
    }
    void send(std::vector<uint8_t> packet) {
        uint8_t sum = 0xFF;
        for (uint8_t v : packet) sum = (uint8_t)(sum - v);
        packet.push_back(sum);
        for (uint8_t v : packet) akiko.write(B + 0x28, 1, v, now);
        lines(2);
    }
    // The next packet in the ring is this one; it waits for it up to a second.
    bool hear(std::vector<uint8_t> packet) {
        for (int i = 0; i < CLOCK / LINE && (uint8_t)(akiko.read(B + 0x1A, 1, now) - rx) < packet.size() + 1; i++) lines(1);
        bool same = true;
        for (uint8_t v : packet) same = ram[0x10000u + rx++] == v && same;
        rx++;
        akiko.write(B + 0x1F, 1, (uint8_t)(rx - 1), now);
        return same;
    }
    uint32_t requests() { return akiko.read(B + 0x04, 4, now); }
};

static void disc_index() {
    Loaded b;
    check(b.hear({0x0A, 1}), "the disc is announced");
    b.send({0x14, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0});
    check(b.hear({0x14, 0}), "its index asked for");
    const std::vector<uint8_t> points[] = {{0x41, 0, 0xA0, 1, 0, 0}, {0x01, 0, 0xA1, 2, 0, 0}, {0x01, 0, 0xA2, 0, 0x11, 0x25}, {0x41, 0, 1, 0, 2, 0}, {0x01, 0, 2, 0, 9, 0x25}};
    int packet = 0;
    for (const auto &p : points)
        for (int time = 0; time < 3; time++, packet++)
            check(b.hear({6, 0x0A, 0, p[0], 0, p[2], 0x99, 0x24, (uint8_t)(packet / 10 << 4 | packet % 10), 0, p[3], p[4], p[5], 0, 0}), "a line of the index");
    b.lines(2000);
    check((uint8_t)b.akiko.read(B + 0x1A, 1, b.now) == b.rx, "nothing after its last line");
}

static void reading() {
    Loaded b;
    b.hear({0x0A, 1});
    b.akiko.write(B + 0x24, 1, 0xAC, b.now);                            // subcode, answers, blocks, sectors
    b.akiko.write(B + 0x20, 2, 0x8002, b.now);
    b.send({0x24, 0, 2, 5, 0, 0, 0, 0x80, 0x40, 0, 0, 0});              // sector 5, two speeds
    check(b.hear({0x24, 2}), "the read is accepted");
    b.lines(30);
    check(!(b.requests() & 0x04000000), "no sector yet");
    while (!(b.requests() & 0x04000000)) b.lines(1);
    const uint8_t *block = &b.ram[0x20000 + 15 * 4096];
    bool same = !block[0] && !block[1] && !block[2] && !block[3];
    for (int i = 4; i < Disc::RAW; i++) same = same && block[i] == (uint8_t)(35 + i);
    check(same, "the sector is in the highest block, its count in front");
    check(b.akiko.read(B + 0x20, 2, b.now) == 2, "its block is taken off the list");
    check((b.requests() & 0x80000000) && b.akiko.read(B + 0x18, 1, b.now) == 100 && b.ram[0x10100 + 1] == 0x40, "its subcode beside");
    b.akiko.write(B + 0x20, 2, 0, b.now);
    const int64_t before = b.now;
    while (!(b.requests() & 0x04000000)) b.lines(1);
    check((b.now - before) * 150 > CLOCK / 2 && (b.now - before) * 150 < CLOCK * 3 / 2, "150 sectors in a second");
    check(b.ram[0x21000 + 3] == 1 && b.ram[0x21000 + 4] == 46, "the next sector");
    b.akiko.write(B + 0x20, 2, 0, b.now);
    b.lines(1000);
    check(!(b.requests() & 0x04000000), "no block free: the drive waits");
    b.akiko.write(B + 0x20, 2, 1, b.now);
    while (!(b.requests() & 0x04000000)) b.lines(1);
    check(b.ram[0x20000 + 3] == 2 && b.ram[0x20000 + 4] == 53, "and no sector is lost");
    b.send({0x34, 0, 7, 0x15, 0, 0, 0, 0x80, 0, 0, 0, 0});              // sector 390: damaged
    check(b.hear({0x34, 2}), "another read");
    b.akiko.write(B + 0x20, 2, 1, b.now);
    for (int i = 0; i < 20000 && !(b.requests() & 0x04000000); i++) b.lines(1);
    check((b.requests() & 0x06000000) == 0x06000000 && b.akiko.read(B + 0x20, 2, b.now) == 1, "a sector that cannot be read is said so");
    b.send({0x44, 0, 9, 0x25, 0, 0, 0, 0x80, 0, 0, 0, 0});
    check(b.hear({0x44, 0xA1}), "a track of sound is not data");
}

static void playing() {
    Loaded b;
    b.hear({0x0A, 1});
    b.send({0x14, 0, 9, 0x25, 0, 0x10, 0x25, 0, 0, 0, 0, 0});           // from 550 to 625: one second
    check(b.hear({0x14, 0x42}) && b.hear({4, 0x0B}), "the track starts");
    b.lines((int)(CLOCK / LINE / 2));
    b.send({0x22});
    check(b.hear({0x22, 9}), "a pause");
    b.send({0x36});
    b.lines((int)(CLOCK / LINE));
    check(b.ram[0x10000u + b.rx + 4] == 2 && b.ram[0x10000u + b.rx + 5] == 1 && b.ram[0x10000u + b.rx + 11] == 9, "where the sound is");
    b.rx = (uint8_t)(b.rx + 16);
    b.send({0x43});
    const int64_t before = b.now;
    check(b.hear({0x43, 9}) && b.hear({4, 1}), "it goes on to its end");
    check(b.now - before > CLOCK * 2 / 5 && b.now - before < CLOCK * 3 / 5, "for the half second left");
    b.send({0x51, 0});
}

// A tone on the disc comes out at the same pitch and at its own level, without a break from one sector to the next, at the rate of the
// Amiga's sound; paused, muted and stopped it is silent, and it goes on where it was.
struct Tone : Authored {
    static constexpr double PI = 3.14159265358979323846;
    double hertz = 1000;
    bool read(int32_t sector, uint8_t *raw) override {
        for (int i = 0; i < CdSound::SECTOR; i++) {
            const double turn = 2 * PI * hertz * (i + (double)(sector - 550) * CdSound::SECTOR) / CdSound::IN_RATE;
            for (int side = 0; side < 2; side++) {
                const int16_t value = (int16_t)std::lround((side ? 8000 : 16000) * std::sin(turn));
                *raw++ = (uint8_t)value;
                *raw++ = (uint8_t)(value >> 8);
            }
        }
        return true;
    }
};

struct Listener : Bench {
    Tone disc;
    std::vector<float> heard;
    int64_t given = 0;
    explicit Listener(double hertz) {
        disc.hertz = hertz;
        akiko.drive.mount(&disc, now);
        send({0x14, 0, 9, 0x25, 0, 0x11, 0x25, 0, 0, 0, 0, 0});         // two seconds from the start of the track
    }
    void send(std::vector<uint8_t> packet) {
        uint8_t sum = 0xFF;
        for (uint8_t v : packet) sum = (uint8_t)(sum - v);
        packet.push_back(sum);
        for (int i = 0; i < 200; i++) { akiko.read(B + 0x28, 1, now); lines(1); }                     // what the drive had to say
        for (uint8_t v : packet) akiko.write(B + 0x28, 1, v, now);
        lines(2);
    }
    // Frames of 313 lines, the samples of each as the Amiga's own sound gives them.
    void frames(int n) {
        for (; n--; ) {
            lines(313);
            const int64_t end = now * CdSound::OUT_RATE / CLOCK;
            std::vector<float> mix((size_t)(end - given) * 2);
            given = end;
            akiko.drive.sound.render(mix.data(), mix.size() / 2, 1);
            heard.insert(heard.end(), mix.begin(), mix.end());
        }
    }
    float loudest() const { float most = 0; for (float v : heard) most = std::max(most, std::fabs(v)); return most; }
    // What is left of one side once the best tone of this pitch is taken away, and the level of that tone.
    void fit(int side, double &level, double &rest) const {
        double s = 0, c = 0, all = 0;
        const size_t n = heard.size() / 2;
        const size_t whole = (size_t)(std::floor(n * disc.hertz / CdSound::OUT_RATE) * CdSound::OUT_RATE / disc.hertz);
        for (size_t i = 0; i < whole; i++) {
            const double turn = 2 * Tone::PI * disc.hertz * (double)i / CdSound::OUT_RATE, v = heard[2 * i + (size_t)side];
            s += v * std::sin(turn); c += v * std::cos(turn); all += v * v;
        }
        level = 2 * std::sqrt(s * s + c * c) / (double)whole;
        rest = std::sqrt(std::max(0.0, all / (double)whole - level * level / 2));
    }
};

static void hearing() {
    for (double hertz : {1000.0, 15000.0}) {
        Listener b(hertz);
        b.frames(20);                                                   // the head is there
        b.heard.clear();
        b.frames(75);                                                   // a second and a half
        double left, right, rest;
        b.fit(1, right, rest);
        b.fit(0, left, rest);
        check(std::fabs(left - 16000 / 32768.0) < 0.002 && std::fabs(right - 8000 / 32768.0) < 0.002, "a tone at its level, each side its own");
        check(rest < left / 1000, "and nothing else, 60 dB down");
    }
    Listener b(1000);
    b.frames(25);
    b.send({0x22});
    b.frames(2);
    b.heard.clear();
    b.frames(10);
    check(b.loudest() == 0, "a pause is silent");
    b.send({0x33});
    b.frames(2);
    b.heard.clear();
    b.frames(20);
    double level, rest;
    b.fit(0, level, rest);
    check(std::fabs(level - 16000 / 32768.0) < 0.002 && rest < level / 1000, "it goes on, whole");
    b.akiko.drive.hear(false);
    b.frames(2);
    b.heard.clear();
    b.frames(10);
    check(b.loudest() == 0, "muted");
    b.akiko.drive.hear(true);
    b.frames(2);
    check(b.loudest() > 0.4f, "the disc went by meanwhile and is heard again");
    b.frames(80);
    b.heard.clear();
    b.frames(5);
    check(b.loudest() == 0, "the end of the piece");
}

int main() {
    identifier();
    converter();
    saves();
    drive();
    disc_index();
    reading();
    playing();
    hearing();
    std::printf(failures ? "%d checks failed\n" : "passed\n", failures);
    return failures ? 1 : 0;
}
