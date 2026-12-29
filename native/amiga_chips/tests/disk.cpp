// The disk: the drive's answers, transfers both ways, the interrupts (MIT). The comparison with vAmiga is check/machine.cpp, kind 7.
#include "test.h"

#include "../src/amiga.h"

#include <algorithm>
#include <cstring>
#include <memory>

using namespace rr_chips;

namespace {

constexpr uint32_t CHIP = 0x80000, SECTOR_MFM = 1088;
// CIA B's port B: everything off; df0 selected with its motor on, its lower head and its upper one, the steps' direction inwards.
constexpr uint8_t NOTHING = 0xff, LOWER = 0x75, UPPER = 0x71;

uint8_t image_byte(uint32_t at) { return static_cast<uint8_t>(at * 167 ^ at >> 9); }

struct Drive {
    Bytes chip = Bytes(CHIP);
    std::unique_ptr<RrDisk> disk = std::make_unique<RrDisk>();
    Machine machine{0, 0, 4, 0};
    RrMemory memory{};

    explicit Drive(bool there = true, bool read_only = false, bool amiga_1200 = false) {
        if (amiga_1200) machine.make_1200();
        Bytes image(901120);
        for (uint32_t at = 0; at < image.size(); at++) image[at] = image_byte(at);
        CHECK(rr_disk_from_adf(disk.get(), image.data(), image.size()));
        memory.chip = chip.data(), memory.chip_size = CHIP, memory.disk = disk.get();
        machine.insert_disk(memory, there, read_only);
        cia(0xbfd300, 0xff), lines(NOTHING);
        custom(0x096, 0x8210), custom(0x07e, 0x4489);
    }
    void cia(uint32_t address, uint8_t value) { machine.write(memory, address, value, true); }
    void custom(uint32_t reg, uint16_t value) { machine.write(memory, 0xdff000 + reg, value, false); }
    uint16_t read(uint32_t reg) {
        uint32_t waited;
        return machine.read(memory, 0xdff000 + reg, false, waited);
    }
    // The drive's lines are latched when it is selected.
    void lines(uint8_t value) { cia(0xbfd100, value); }
    void motor_on() { lines(0x7f), lines(LOWER); }
    // The drive's answers that are there (low), as bits: 0 the disk was changed, 1 protected, 2 track 0, 3 ready.
    int answers() {
        uint32_t waited;
        return ~machine.read(memory, 0xbfe001, true, waited) >> 2 & 15;
    }
    void step(bool outwards) {
        const uint8_t still = static_cast<uint8_t>(LOWER | outwards << 1);
        lines(still & ~1), lines(still), wait(11000);
    }
    void wait(uint32_t clocks) { machine.run(memory, clocks); }
    void transfer(uint16_t length, uint32_t to = 0x10000) {
        custom(0x020, static_cast<uint16_t>(to >> 16)), custom(0x022, static_cast<uint16_t>(to));
        custom(0x024, 0x4000), custom(0x09c, 0x1002);
        custom(0x024, length), custom(0x024, length);
    }
    // Until DSKBLK; false: not within two revolutions.
    bool done() {
        for (int n = 0; n < 2000; n++, wait(710))
            if (read(0x01e) & 2) return true;
        return false;
    }
    uint16_t ram(uint32_t at) const { return word(chip, 0x10000 + at); }
    uint32_t data_bits(uint32_t at) const { return (uint32_t{ram(at)} << 16 | ram(at + 2)) & 0x55555555; }
    uint32_t split(uint32_t at, uint32_t apart) const { return data_bits(at) << 1 | data_bits(at + apart); }
};

}  // namespace

TEST(disk_image_becomes_tracks_and_a_transfer_brings_a_sector) {
    Drive drive;
    drive.motor_on();
    drive.custom(0x09e, 0x8400);
    drive.transfer(0x8000 | 600);
    CHECK(drive.done());
    // The first word after the sync word is the second sync word; then the header.
    SAME(drive.ram(0), 0x4489);
    const uint32_t header = drive.split(2, 4), sector = header >> 8 & 0xff;
    SAME(header >> 24, 0xff), SAME(header >> 16 & 0xff, 0), SAME(sector + (header & 0xff), 11);
    uint32_t sum = 0;
    for (uint32_t at = 0; at < 1024; at += 4) sum ^= drive.data_bits(58 + at);
    SAME(sum, drive.split(50, 4));
    for (uint32_t at = 0; at < 512; at += 4) {
        const uint32_t from = sector * 512 + at;
        SAME(drive.split(58 + at, 512), uint32_t{image_byte(from)} << 24 | uint32_t{image_byte(from + 1)} << 16 | uint32_t{image_byte(from + 2)} << 8 | image_byte(from + 3));
    }
    SAME(drive.ram(1200), 0);
}

TEST(disk_transfer_starts_with_the_second_write_and_tells_its_end_once) {
    Drive drive;
    drive.motor_on();
    drive.transfer(0x4000);
    drive.custom(0x024, 0x8010);
    drive.wait(3000);
    SAME(drive.ram(0), 0), SAME(drive.read(0x01e) & 2, 0), SAME(drive.read(0x01a) & 0x4000, 0);
    drive.custom(0x024, 0x8010);
    SAME(drive.read(0x01a) & 0x4000, 0x4000);
    CHECK(drive.done());
    CHECK(drive.ram(30) != 0), SAME(drive.ram(32), 0);
    drive.custom(0x09c, 2), drive.wait(100000);
    SAME(drive.read(0x01e) & 2, 0);
    // No words at all: the end is there at once.
    drive.transfer(0x8000), drive.wait(4);
    SAME(drive.read(0x01e) & 2, 2);
}

TEST(disk_words_follow_a_sync_word_found_at_any_bit) {
    Drive drive;
    RrDisk &disk = *drive.disk;
    // The whole track goes on by three bits.
    for (uint32_t at = RR_TRACK_BYTES - 1; at > 0; at--) disk.track[0][at] = static_cast<uint8_t>(disk.track[0][at] >> 3 | disk.track[0][at - 1] << 5);
    drive.motor_on();
    drive.custom(0x09e, 0x8400);
    drive.transfer(0x8000 | 20);
    CHECK(drive.done());
    SAME(drive.ram(0), 0x4489), SAME(drive.split(2, 4) >> 16, 0xff00);
}

TEST(disk_every_sync_word_moves_the_words_when_they_follow_it) {
    // The second sync word comes in the middle of a word. As vAmiga does it, it is told and moves nothing.
    for (const bool like_vamiga : {false, true}) {
        Drive drive;
        std::memset(drive.disk->track[0], 0xaa, RR_TRACK_BYTES);
        for (const int at : {100, 201}) drive.disk->track[0][at] = 0x44, drive.disk->track[0][at + 1] = 0x89;
        drive.disk->track[0][203] = 0x11;
        drive.machine.disk.like_vamiga = like_vamiga;
        drive.motor_on();
        drive.custom(0x09e, 0x8400);
        drive.transfer(0x8000 | 80);
        CHECK(drive.done());
        SAME(drive.ram(98), 0xaa44), SAME(drive.ram(100), like_vamiga ? 0x8911 : 0x11aa);
    }
}

// The game Overkill asks for its second disk and waits for a drive that is ready.
TEST(disk_drive_with_no_disk_in_is_never_ready) {
    Drive drive;
    drive.motor_on(), drive.wait(1400000);
    SAME(drive.answers() & 8, 8);
    drive.machine.insert_disk(drive.memory, false, false);
    SAME(drive.answers() & 8, 0);
    drive.wait(1400000);
    SAME(drive.answers() & 8, 0);
    drive.machine.insert_disk(drive.memory, true, false);
    SAME(drive.answers() & 8, 8);
}

TEST(disk_is_written_unless_it_is_protected) {
    for (const bool read_only : {false, true}) {
        Drive drive(true, read_only);
        const auto before = std::make_unique<RrDisk>(*drive.disk);
        drive.motor_on(), drive.wait(100000);
        SAME(drive.answers() >> 1 & 1, read_only);
        for (uint32_t at = 0; at < 200; at++) drive.chip[0x10000 + at] = 0xc3;
        drive.transfer(0xc000 | 100);
        CHECK(drive.done());
        SAME(drive.machine.disk.written, !read_only);
        SAME(std::count(drive.disk->track[0], drive.disk->track[0] + RR_TRACK_BYTES, 0xc3), read_only ? 0 : 200);
        drive.disk->track[0][0] = before->track[0][0];
        CHECK(!std::memcmp(drive.disk->track[1], before->track[1], sizeof before->track - sizeof before->track[0]));
    }
}

// A disk that goes out takes with it that it was written on: the next one was not.
TEST(disk_that_goes_in_was_not_written_on) {
    Drive drive;
    drive.motor_on(), drive.wait(100000);
    drive.transfer(0xc000 | 100);
    CHECK(drive.done());
    CHECK(drive.machine.disk.written);
    drive.machine.insert_disk(drive.memory, false, false);
    drive.machine.insert_disk(drive.memory, true, false);
    CHECK(!drive.machine.disk.written);
}

TEST(disk_drive_answers_only_when_it_is_selected) {
    Drive drive;
    SAME(drive.answers(), 0);
    drive.lines(LOWER | 0x80);
    // In, but the head has not moved since; on track 0; its motor off.
    SAME(drive.answers(), 0b0101);
    drive.step(false);
    SAME(drive.answers(), 0);
    drive.step(true);
    SAME(drive.answers(), 0b0100);
    // Out: at once; and back: when the head moves.
    drive.machine.insert_disk(drive.memory, false, false);
    SAME(drive.answers(), 0b0111);
    drive.step(false);
    SAME(drive.answers(), 0b0011);
    drive.machine.insert_disk(drive.memory, true, false);
    SAME(drive.answers(), 0b0001);
    drive.step(false);
    SAME(drive.answers(), 0);
}

TEST(disk_motor_needs_its_time) {
    Drive drive;
    drive.motor_on();
    drive.wait(1300000);
    SAME(drive.answers() >> 3, 0);
    drive.wait(40000);
    SAME(drive.answers() >> 3, 1);
    // Its line counts only while the drive is being selected.
    drive.lines(LOWER | 0x80), drive.wait(400000);
    SAME(drive.answers() >> 3, 1);
    drive.lines(NOTHING), drive.lines(LOWER | 0x80), drive.wait(300000);
    SAME(drive.answers() >> 3, 0);
    CHECK(!drive.machine.disk.motor_is_on());
}

TEST(disk_motor_goes_on_when_its_line_rises_with_the_write_that_selects) {
    Drive drive;
    drive.motor_on();
    drive.lines(0x7f), drive.lines(LOWER | 0x80);
    CHECK(drive.machine.disk.motor_is_on());
    drive.lines(NOTHING), drive.lines(LOWER | 0x80);
    CHECK(!drive.machine.disk.motor_is_on());
}

TEST(disk_transfer_that_ends_as_a_byte_does_loses_no_byte) {
    const auto disk = std::make_unique<RrDisk>();
    const Bytes image(901120);
    CHECK(rr_disk_from_adf(disk.get(), image.data(), image.size()));
    Disk drive;
    drive.insert(0, disk.get(), true, false);
    drive.control(1, disk.get(), 0x7f), drive.control(2, disk.get(), LOWER);
    for (int n = 0; n < 2; n++) drive.write_length(3, disk.get(), 0x8001, false);
    while (!drive.slots()) drive.byte(disk.get(), false);
    // The slot has the very clock in which the next byte is over, and comes before it.
    const uint64_t now = drive.next;
    SAME(drive.slot_done(now, disk.get(), 0), Disk::BLOCK_DONE);
    SAME(drive.next, now);
    drive.byte(disk.get(), false);
    CHECK(drive.next > now);
}

TEST(disk_head_with_nothing_under_it_hears_ones_even_while_it_settles) {
    Drive drive(false);
    drive.motor_on();
    drive.lines(LOWER & ~3), drive.lines(LOWER & ~2);
    drive.wait(1000);
    SAME(drive.read(0x01a) & 0xff, 0xff);
}

TEST(disk_interrupts_of_the_1200_come_when_the_machine_says_they_can) {
    Drive drive(true, false, true);
    drive.motor_on();
    drive.custom(0x09a, 0xc002);
    // No words: at once.
    drive.transfer(0x8000);
    SAME(drive.machine.interrupt_level(), 1);
    // And with the last word: never within the clocks for which the CPU may leave the machine alone.
    for (int words = 1; words < 40; words++) {
        drive.transfer(static_cast<uint16_t>(0x8000 | words));
        for (int n = 0; n < 40000 && !drive.machine.interrupt_level(); n++) {
            drive.wait(drive.machine.still());
            if (drive.machine.interrupt_level()) return CHECK(!"no interrupt while the machine stands still");
            drive.wait(1);
        }
        SAME(drive.machine.interrupt_level(), 1);
    }
}

TEST(disk_heads_read_the_track_they_are_on) {
    Drive drive;
    drive.motor_on();
    drive.custom(0x09e, 0x8400);
    for (int n = 0; n < 3; n++) drive.step(false);
    drive.wait(60000);
    for (const uint8_t lines : {LOWER, UPPER}) {
        drive.lines(lines);
        drive.transfer(0x8000 | 20);
        CHECK(drive.done());
        SAME(drive.split(2, 4) >> 16, 0xff00 | 6 | (lines == UPPER));
    }
    SAME(drive.machine.disk.head_at(), 3);
    for (int n = 0; n < 100; n++) drive.step(false);
    SAME(drive.machine.disk.head_at(), 83);
}

TEST(disk_index_comes_every_fifth_of_a_second) {
    Drive drive;
    drive.motor_on();
    int pulses = 0;
    uint64_t first = 0, last = 0;
    drive.cia(0xbfdd00, 0x90);
    for (int n = 0; n < 72000; n++) {
        drive.wait(50);
        uint32_t waited;
        if (!(drive.machine.read(drive.memory, 0xbfdd00, true, waited) & 0x10)) continue;
        last = drive.machine.agnus.now;
        if (pulses++ == 0) first = last;
    }
    CHECK(pulses >= 5);
    const uint64_t each = (last - first) / static_cast<uint64_t>(pulses - 1);
    CHECK(each > 709300 && each < 709500);
}

TEST(disk_nobody_uses_has_nothing_to_do) {
    Drive drive;
    SAME(drive.machine.disk.next, UINT64_MAX);
    drive.lines(LOWER | 0x80);
    SAME(drive.machine.disk.next, UINT64_MAX);
    drive.motor_on();
    CHECK(drive.machine.disk.next != UINT64_MAX);
    // Its motor on, but not selected: the disk turns, and nobody listens.
    drive.lines(NOTHING);
    SAME(drive.machine.disk.next, UINT64_MAX);
}

TEST(disk_tracks_of_other_lengths_pass_in_the_same_time) {
    Drive drive;
    drive.disk->length[0] = 13000;
    std::fill_n(drive.disk->track[0], 13000, uint8_t{0xaa});
    drive.disk->track[0][12999] = 0x44, drive.disk->track[0][0] = 0x89;
    drive.motor_on();
    // Its only sync word goes over the index.
    uint64_t found[3];
    for (uint64_t &at : found) {
        drive.custom(0x09c, 0x1000);
        while (!(drive.machine.paula.intreq & 0x1000)) drive.wait(1);
        at = drive.machine.agnus.now;
    }
    SAME(found[2] - found[1], Disk::REVOLUTION), SAME(found[1] - found[0], Disk::REVOLUTION);
}
