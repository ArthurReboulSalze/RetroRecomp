// Checks of the CDTV's board without an Amiga: its place on the bus, the memory a battery keeps, the drive's answers, a transfer of an authored
// disc's sectors into memory, a track of sound with its volume, the whole of it as a state, and what a window shows of its picture (tests/test_amiga_cd32_machine.py builds and runs
// it). It drives the board as the machine's own cdtv.device does. Original Retro-Recomp code, MIT.
#include "../amiga_cd32/cd_board.h"
#include "../amiga_cd32/cd32_sound.h"
#include "../amiga_cd32/cd32_view.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <initializer_list>
#include <memory>
#include <vector>

using namespace rr_cd32;

static int failures = 0;
static void check(bool passed, const char *what) { if (!passed) { std::printf("FAILED %s\n", what); failures++; } }

static constexpr int64_t CLOCK = 28375160, LINE = 1816, SECTOR_LINES = CLOCK / 75 / LINE + 2;
static constexpr uint32_t B = 0xE90000;

// 300 sectors of data, whose every byte tells its sector, then 150 of a sound that does not move.
struct Authored : Disc {
    std::vector<Track> all = {{1, 0, 0, false}, {2, 300, 300, true}};
    const std::vector<Track> &tracks() const override { return all; }
    int32_t sectors() const override { return 450; }
    bool read(int32_t sector, uint8_t *raw) override {
        if (sector < 0 || sector >= 450) return false;
        if (sector < 300) { std::memset(raw, sector & 0xFF, RAW); std::memset(raw, 0xEE, 16); return true; }
        for (int i = 0; i < RAW; i += 2) { raw[i] = 0x00; raw[i + 1] = 0x20; }
        return true;
    }
};

struct Bench {
    std::vector<uint8_t> ram = std::vector<uint8_t>(0x100000);
    std::unique_ptr<Board> board = model.board(CLOCK, LINE, {this, [](void *s, uint32_t a) { return static_cast<Bench *>(s)->ram[a]; },
                                                             [](void *s, uint32_t a, uint8_t v) { static_cast<Bench *>(s)->ram[a] = v; }});
    int64_t now = 0;
    uint8_t get(uint32_t at) { return (uint8_t)board->read(at, 1, now, true); }
    void set(uint32_t at, uint8_t value) { board->write(at, 1, value, now); }
    void lines(int64_t n) { while (n--) board->line(now += LINE, true); }

    // expansion.library: the low half of the address first, then the high one, which moves the board there.
    void configure() { set(0xE8004A, 0x90); set(0xE80048, 0xE0); }
    void ports() {
        set(B + 0xBD, 0xF1);                            // port C is five interrupts
        set(B + 0xB3, 0x03);
        set(B + 0xB9, 0xE3);
        set(B + 0xBB, 0x0E);
    }
    void lines_of_drive(bool command) { set(B + 0xB3, command ? 0x00 : 0x01); }
    void send(std::initializer_list<uint8_t> bytes) { lines_of_drive(true); for (uint8_t b : bytes) set(B + 0xA1, b); }
    std::vector<uint8_t> answer(int count) {
        std::vector<uint8_t> out;
        for (int i = 0; i < 200 && (int)out.size() < count; i++) {
            lines(1);
            if (get(B + 0xBF) & 8) out.push_back(get(B + 0xA1));
        }
        return out;
    }
    uint8_t status() { send({0x81}); const auto got = answer(1); return got.empty() ? 0xFF : got[0]; }
    void transfer(uint32_t to, uint32_t words) {
        set(B + 0x43, 0x90);
        board->write(B + 0x80, 4, words, now);
        board->write(B + 0x84, 4, to, now);
        board->write(B + 0xE0, 2, 0, now);
    }
};

static void on_the_bus() {
    Bench b;
    check((b.get(0xE80000) & 0xF0) == 0xC0 && (b.get(0xE80002) & 0xF0) == 0x10, "a board of 64 KiB with no memory");
    check((~b.get(0xE80006) & 0xF0) == 0x30, "product 3");
    check((~b.get(0xE80010) & 0xF0) == 0x00 && (~b.get(0xE80012) & 0xF0) == 0x20 && (~b.get(0xE80014) & 0xF0) == 0x00 && (~b.get(0xE80016) & 0xF0) == 0x20, "maker 514");
    b.configure();
    check(b.get(0xE80000) == 0xFF, "it leaves the place where boards are found");
    check(b.get(B + 0x91) == 0xFF && b.get(B + 0x93) == 0xFF, "no SCSI chip");
    check(b.get(0xE00000) == 0xFF, "no memory card");
}

static void battery() {
    Bench b;
    b.board->write(0xDC8000, 2, 0x424B, 0);
    b.board->write(0xDC87FE, 2, 0x1234, 0);
    check(b.board->read(0xDC8800, 2, 0, true) == 0x424B, "2 KiB, which repeat");
    const std::vector<uint8_t> kept = b.board->saves();
    check(kept.size() == model.saves_bytes && kept[0] == 0x42 && kept[0x7FF] == 0x34, "what is kept");
    Bench other;
    other.board->load_saves(kept.data());
    check(other.board->read(0xDC87FE, 2, 0, true) == 0x1234, "and given back");
}

static void drive() {
    Bench b;
    Authored disc;
    b.configure();
    b.ports();
    check(!(b.status() & 0x40), "no disc");
    b.board->insert(&disc, b.now);
    b.lines(1);
    check(b.board->irq() && (b.get(B + 0xBF) & 4), "a disc put in is told by an interrupt");
    check((b.status() & 0x41) == 0x41, "a disc, and ready");
    b.send({0x89, 0, 0, 0, 0, 0, 0});
    check(b.answer(5) == std::vector<uint8_t>({1, 2, 0, 8, 0}), "two tracks, the end at 00:08:00");
    b.send({0x8A, 0, 2, 0, 0, 0, 0});
    check(b.answer(8) == std::vector<uint8_t>({0, 0x10, 2, 0, 0, 0, 1, 0x2C}), "track 2: sound, from sector 300");

    b.send({0x84, 0x02, 0x08, 0, 0, 0x0F, 0});
    b.send({0x02, 0, 0, 7, 0, 2, 0});
    b.transfer(0x1000, 2048);
    b.lines_of_drive(false);
    b.lines(1);
    check(!(b.get(B + 0x41) & 0x10), "no interrupt before the data");
    b.lines(5 * SECTOR_LINES);
    check((b.get(B + 0x41) & 0x10) && b.board->irq(), "the end of the transfer is told");
    check(b.ram[0xFFF] == 0 && b.ram[0x1000] == 7 && b.ram[0x17FF] == 7 && b.ram[0x1800] == 8 && b.ram[0x1FFF] == 8 && b.ram[0x2000] == 0, "two sectors of 2,048 bytes, no byte more");
    b.board->write(B + 0xE4, 2, 0, b.now);
    check(!(b.get(B + 0x41) & 0x10), "the interrupt is taken back");
    check((b.status() & 0x20) && !(b.status() & 0x10), "the motor turns, no error");

    b.send({0x02, 0, 1, 0x2C, 0, 1, 0});                // sound is not read as data
    b.lines(60 * SECTOR_LINES);
    check(b.status() & 0x10, "an error is told");
    b.send({0x82, 0, 0, 0, 0, 0, 0});
    check(b.answer(6).size() == 6 && !(b.status() & 0x10), "and cleared when asked for");
}

// Sectors 7 and 8 asked for, a transfer of the two armed to $1000, and the first of them under way.
static void half_read(Bench &b) {
    b.send({0x84, 0x02, 0x08, 0, 0, 0x0F, 0});
    b.send({0x02, 0, 0, 7, 0, 2, 0});
    b.transfer(0x1000, 2048);
    b.lines_of_drive(false);
    for (int64_t n = 0; n < 10 * SECTOR_LINES && b.ram[0x1000] != 7; n++) b.lines(1);
}

static void read_interrupted() {
    Authored disc;
    {   // The driver asks for the status in the middle of a copy: it is told, and the copy goes on where it was.
        Bench b;
        b.configure();
        b.ports();
        b.board->insert(&disc, 0);
        half_read(b);
        check(b.ram[0x1000] == 7 && b.ram[0x17FF] == 0, "the copy of a sector takes several lines");
        check((b.status() & 0x71) == 0x61, "the status is told during a copy");
        b.lines(3);
        check(b.ram[0x17FF] == 0, "nothing is copied while the drive is spoken to");
        b.lines_of_drive(false);
        b.lines(5 * SECTOR_LINES);
        bool whole = b.ram[0x2000] == 0;
        for (int i = 0; i < 4096; i++) whole = whole && b.ram[(size_t)(0x1000 + i)] == 7 + i / 2048;
        check(whole && (b.get(B + 0x41) & 0x10), "a command during a copy costs it no byte");
    }
    {   // Past the end of the disc: an error, no byte, no end of the transfer.
        Bench b;
        b.configure();
        b.ports();
        b.board->insert(&disc, 0);
        for (const std::initializer_list<uint8_t> &read : {std::initializer_list<uint8_t>{0x02, 0, 1, 0xC2, 0, 2, 0}, {0x02, 0xFF, 0xFF, 0xFF, 0, 2, 0}}) {
            b.send(read);
            b.transfer(0x1000, 2048);
            b.lines_of_drive(false);
            b.lines(200 * SECTOR_LINES);
            check((b.status() & 0x10) && !(b.get(B + 0x41) & 0x10) && !b.ram[0x1000], "a sector past the end of the disc is an error");
            b.send({0x82, 0, 0, 0, 0, 0, 0});
            check(b.answer(6).size() == 6, "which is told");
        }
    }
    {   // The console restarts in the middle of a read: nothing more is copied, and the board is found and read again.
        Bench b;
        b.configure();
        b.ports();
        b.board->insert(&disc, 0);
        half_read(b);
        b.board->reset(b.now);
        const std::vector<uint8_t> before = b.ram;
        b.lines(5 * SECTOR_LINES);
        check(b.ram == before && !b.board->irq(), "a restart ends the read");
        check((b.get(0xE80000) & 0xF0) == 0xC0, "and the board is found again");
        b.ram.assign(b.ram.size(), 0);
        b.configure();
        b.ports();
        half_read(b);
        b.lines(5 * SECTOR_LINES);
        check(b.ram[0x1000] == 7 && b.ram[0x1FFF] == 8 && (b.get(B + 0x41) & 0x10), "and read as at the start");
    }
}

static void loud(Bench &b, int level) {
    const int word = level << 4;
    for (int bit = 0; bit < 16; bit++) {
        const uint8_t data = word >> bit & 1 ? 0x20 : 0;
        b.set(B + 0xB3, (uint8_t)(0x03 | data));
        b.set(B + 0xB3, (uint8_t)(0x43 | data));
    }
    b.set(B + 0xB3, 0x03);
    b.set(B + 0xB3, 0x83);
    b.set(B + 0xB3, 0x03);
}

static void sound() {
    Bench b;
    Authored disc;
    b.configure();
    b.ports();
    b.board->insert(&disc, 0);
    loud(b, 0x3FF);
    b.send({0x0B, 2, 1, 0, 0, 0, 0});
    check(!(b.status() & 0x10), "a track is played");
    b.lines(60 * SECTOR_LINES);
    check((b.status() & 0x24) == 0x24 && b.board->playing(), "it is under way");
    b.send({0x87, 0, 0, 0, 0, 0, 0});
    const std::vector<uint8_t> place = b.answer(13);
    check(place.size() == 13 && place[0] == 0x11 && place[2] == 2, "its place is told");
    // The same machine taken back from a state goes on in the same way.
    std::vector<uint8_t> state(b.board->state_size());
    b.board->save(state.data());
    const int64_t at = b.now;
    b.lines(100);
    const uint8_t later = b.status();
    std::vector<uint8_t> first(state.size()), second(state.size());
    b.board->save(first.data());
    b.now = at;
    b.board->load(state.data(), true, &disc);
    b.lines(100);
    check(b.status() == later, "a state taken back answers the same");
    b.board->save(second.data());
    check(first == second, "and ends in the same state");
    b.lines(160 * SECTOR_LINES);
    check(!(b.status() & 0x04) && !b.board->playing(), "it ends by itself");
    // A stop is told twice, or cdtv.device never gives back the play it stops (Defender of the Crown II).
    b.send({0x0B, 2, 1, 0, 0, 0, 0});
    b.lines(60 * SECTOR_LINES);
    b.status();
    b.send({0x0A, 0, 0, 0, 0, 0, 0});
    check((b.status() & 0x04) && !b.board->playing(), "a stop is told at once, still playing, and nothing is heard");
    b.lines(2 * SECTOR_LINES);
    check(!(b.status() & 0x24), "then the disc is still");
    // However late the console asks, it reads the two (a driver kept waiting for more than a sector); a command that wants the motor finds it on after the stop.
    for (const int64_t late : {(int64_t)0, (int64_t)50, SECTOR_LINES - 1, SECTOR_LINES + 1, 2 * SECTOR_LINES, 20 * SECTOR_LINES}) for (const int motor : {0, 0x04, 0x01, 0x89}) {
        b.send({0x0B, 2, 1, 0, 0, 0, 0});
        b.lines(60 * SECTOR_LINES);
        b.status();
        b.send({0x0A, 0, 0, 0, 0, 0, 0});
        if (motor) b.send({(uint8_t)motor, 0, 0, 0, 0, 0, 0});
        if (motor == 0x89) b.answer(5);
        b.lines(late);
        check((b.status() & 0x24) == 0x24, "a late reader is told of the stop under way");
        b.lines(SECTOR_LINES / 2);
        check(!(b.get(B + 0xBF) & 4), "its end is not told with the answer");
        b.lines(2 * SECTOR_LINES);
        check(b.get(B + 0xBF) & 4, "it is told by itself, later");
        check((b.status() & 0x24) == (motor ? 0x20 : 0), "then of its end, and the motor is as the last command wants it");
        b.send({0x05, 0, 0, 0, 0, 0, 0});
        b.status();
    }
}

// The part of the picture a player is shown: in the middle of what the program opens, whatever the console's own screen was.
static void view() {
    View pal(720, 284, false);
    const auto wait = [&](int frames) { while (frames--) pal.frame(); };
    pal.window(4, 1, 720, 284);
    wait(1);
    check(pal.shown() == Rect{4, 1, 716, 283}, "the console's own screen is shown whole");
    wait(60);
    pal.window(98, 16, 706, 231);
    wait(1);
    check(pal.shown() == Rect{80, 0, 640, 256}, "a smaller window is given a standard screen, as far in the middle as the picture goes");
    pal.window(66, 16, 706, 272);
    wait(1);
    check(pal.shown().x == 80, "a change soon after another waits");
    wait(30);
    check(pal.shown() == Rect{66, 16, 640, 256}, "and is taken when it holds");
    wait(60);
    pal.window(300, 100, 310, 110);
    wait(60);
    check(pal.shown() == Rect{66, 16, 640, 256}, "a sliver is no screen");
    for (int time = 0; time < 40; time++) { pal.window(66, 16, time % 2 ? 706 : 640, 272); wait(10); }
    check(pal.shown() == Rect{66, 16, 640, 256}, "a window that goes back and forth does not shake the picture");
    View ntsc(720, 236, true);
    check(ntsc.shown().h == 200, "NTSC has fewer lines");
}

int main() {
    view();
    on_the_bus();
    battery();
    drive();
    read_interrupted();
    sound();
    if (!failures) std::printf("passed\n");
    return failures != 0;
}
