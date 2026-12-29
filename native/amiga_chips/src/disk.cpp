// The disk: see disk.h (MIT).
#include "disk.h"

#include <algorithm>

namespace rr_chips {
namespace {

// The lines of CIA B's port B; all but DIR and SIDE are active when low.
constexpr uint8_t STEP = 0x01, OUTWARDS = 0x02, LOWER_SIDE = 0x04, SELECT = 0x08, MOTOR = 0x80;
// The drive's answers in CIA A's port A, active when low.
constexpr uint8_t CHANGED = 0x04, PROTECTED = 0x08, TRACK_0 = 0x10, READY = 0x20;
constexpr uint8_t LAST_CYLINDER = RR_DISK_TRACKS / 2 - 1;
// In colour clocks: the motor's way up and down (380 and 80 ms), the shortest pause between two steps (40 us), and how long the head
// gives nothing useful after one (11.8 ms).
constexpr uint64_t MOTOR_UP = 1330000, MOTOR_DOWN = 280000, STEP_PAUSE = 140, SETTLES = 42000;
// WORDEQUAL stays for about a bit.
constexpr uint64_t EQUAL_CLOCKS = 8;
// DSKLEN: transfers are on, and go to the disk.
constexpr uint16_t LENGTH_ON = 0x8000, TO_DISK = 0x4000;

}  // namespace

// The controller's own clock, which every byte of a standard track keeps to: the last one not after `now`. It is there since the machine's
// first clock but one.
uint64_t Disk::grid(uint64_t now) { return now - (now + BYTE_CLOCKS - 1) % BYTE_CLOCKS; }

// ---- the drive

void Disk::insert(uint64_t now, const RrDisk *disk, bool there, bool read_only) {
    catch_up(now, disk);
    in = there && disk, is_protected = read_only;
    changed = true, written = false;
    // A hand puts a disk in with any part of it under the head: here with its index there.
    if (in) start = grid(now), angle = 0;
    aim(now, disk);
}

void Disk::control(uint64_t now, const RrDisk *disk, uint8_t pins) {
    const uint8_t before = lines;
    if (pins == before) return;
    catch_up(now, disk);
    lines = pins;
    const bool selects = !(pins & SELECT);
    const bool turned = turns();
    // The motor's line counts when the drive is selected: it keeps its state until the next time. A line that changes with the very write that
    // selects comes too late to stop it, as observed in vAmiga: the motor runs if the line was low before or is now.
    if (selects && (before & SELECT) && motor == !!(pins & before & MOTOR)) {
        const uint64_t way = motor ? MOTOR_UP : MOTOR_DOWN;
        // How much of the last change is still to be done is already there of this one.
        const uint64_t undone = motor_done > now ? motor_done - now : 0, back = motor ? MOTOR_DOWN : MOTOR_UP;
        motor = !motor;
        motor_done = now + back - undone * back / way;
    }
    if (selects && (pins & STEP) && !(before & STEP)) step(now, pins & OUTWARDS);
    selected = selects;
    side = !(pins & LOWER_SIDE);
    if (turns() != turned) turn(now, !turned);
    aim(now, disk);
}

void Disk::turn(uint64_t now, bool on) {
    if (on)
        start = grid(now) - angle;
    else
        angle = static_cast<uint32_t>((now - start) % REVOLUTION / BYTE_CLOCKS * BYTE_CLOCKS);
}

void Disk::step(uint64_t now, bool outwards) {
    if (now < rested) return;
    if (in) changed = false;
    if (outwards ? cylinder == 0 : cylinder == LAST_CYLINDER) return;
    cylinder = static_cast<uint8_t>(cylinder + (outwards ? -1 : 1));
    rested = now + STEP_PAUSE, settled = now + SETTLES;
}

uint8_t Disk::status(uint64_t now) const {
    if (!selected) return 0xff;
    // With its motor off a drive tells what it is through READY; an internal one says nothing. With no disk in it is never ready.
    const bool is_ready = in && motor == (now >= motor_done);
    return static_cast<uint8_t>(~((changed ? CHANGED : 0) | (!in || is_protected ? PROTECTED : 0) | (cylinder ? 0 : TRACK_0) | (is_ready ? READY : 0)));
}

// Which byte is under the head, and when it is over.
void Disk::aim(uint64_t now, const RrDisk *disk) {
    next = is_busy() ? grid(now) + BYTE_CLOCKS : UINT64_MAX;
    const uint64_t count = track_length(disk);
    if (turns() && now - start >= REVOLUTION) start += (now - start) / REVOLUTION * REVOLUTION;
    at = static_cast<uint32_t>((turns() ? now - start : angle) * count / REVOLUTION);
    if (passes()) next = start + ((at + 1) * uint64_t{REVOLUTION} + count - 1) / count;
    idle = now;
}

// The controller goes on taking bytes where nothing passes, one like the other: only DSKBYTR tells.
void Disk::catch_up(uint64_t now, const RrDisk *disk) {
    if (next != UINT64_MAX || grid(now) <= idle) return;
    last = under_head(now, disk), ready = true;
    idle = now;
}

// What the head hears: with no disk nothing changes, and while it settles it hears anything (here the same each time).
uint8_t Disk::under_head(uint64_t now, const RrDisk *disk) const {
    if (!selected) return 0;
    if (!in) return 0xff;
    return now < settled ? grid(now) / BYTE_CLOCKS & 1 ? 0x05 : 0x45 : disk->track[track()][at];
}

// ---- the controller

Disk::News Disk::byte(RrDisk *disk, bool words_align) {
    const uint64_t now = next;
    News news;
    const bool nothing_to_write = state == State::Write && !filled;
    if (state != State::Write)
        news.interrupts = hear(now, under_head(now, disk), words_align);
    else if (!nothing_to_write)
        put(disk, at, take_byte());
    if (!passes()) {
        next = is_busy() ? now + BYTE_CLOCKS : UINT64_MAX;
        idle = now;
        return news;
    }
    if (like_vamiga && nothing_to_write) {
        start += BYTE_CLOCKS, next += BYTE_CLOCKS;
        return news;
    }
    const uint32_t count = track_length(disk);
    if (++at >= count) at = 0, start += REVOLUTION, news.index = true;
    next = start + ((at + 1) * uint64_t{REVOLUTION} + count - 1) / count;
    return news;
}

// Eight bits from the head.
uint16_t Disk::hear(uint64_t now, uint8_t byte, bool words_align) {
    uint16_t interrupts = 0;
    for (int bit = 7; bit >= 0; bit--) {
        shift = static_cast<uint16_t>(shift << 1 | (byte >> bit & 1));
        bits++;
        if (!(bits & 7)) last = static_cast<uint8_t>(shift), ready = true;
        // Nobody fetched the words before, and there is room for three: the oldest is lost.
        if (bits == 8 && state == State::Read && filled == 3) drop_word();
        if (bits == 16) {
            bits = 0;
            if (state == State::Read) fifo[filled++] = shift;
        }
        if (shift != sync) continue;
        interrupts = SYNC_FOUND, equal_until = now + EQUAL_CLOCKS;
        // With WORDSYNC every sync word is where a word ends, not only the first.
        if ((words_align && !like_vamiga) || state == State::Wait) bits = 0;
        if (state == State::Wait) state = State::Read;
    }
    return interrupts;
}

uint16_t Disk::write_length(uint64_t now, const RrDisk *disk, uint16_t value, bool words_align) {
    const bool again = length & value & LENGTH_ON;
    length = value;
    catch_up(now, disk);
    uint16_t interrupts = 0;
    if (!(value & LENGTH_ON)) {
        state = State::Off;
    } else if (again) {
        // Only the second write in a row starts a transfer, and its end begins the count again.
        left = value & 0x3fff, filled = 0, bits = 0, half = false;
        if (left)
            state = value & TO_DISK ? State::Write : words_align ? State::Wait : State::Read;
        else
            state = State::Off, interrupts = BLOCK_DONE;
    }
    aim(now, disk);
    return interrupts;
}

uint16_t Disk::read_byte(uint64_t now, const RrDisk *disk, bool dma) {
    catch_up(now, disk);
    const auto value = static_cast<uint16_t>(ready << 15 | (is_busy() && dma) << 14 | (length & TO_DISK) >> 1 | (now < equal_until) << 12 | last);
    ready = false;
    return value;
}

uint8_t Disk::slots() const {
    if (state == State::Read) return static_cast<uint8_t>(std::min<unsigned>(filled, left));
    return state == State::Write ? static_cast<uint8_t>(std::min(3u - filled, unsigned{left})) : uint8_t{0};
}

// One of the slots has passed. `value`: the word it brought from RAM.
uint16_t Disk::slot_done(uint64_t now, RrDisk *disk, uint16_t value) {
    if (state == State::Write)
        fifo[filled++] = value;
    else
        drop_word();
    if (--left) return 0;
    // The end is told with the last slot. What is still to be written goes to its place at once: a program need not wait for it.
    if (state == State::Write)
        for (uint32_t place = at; filled; place++) {
            put(disk, place, take_byte());
            if (like_vamiga) start -= BYTE_CLOCKS;
        }
    state = State::Off, length = 0;
    // The byte that ends with this very clock is still to come.
    if (next > now) aim(now, disk);
    return BLOCK_DONE;
}

void Disk::put(RrDisk *disk, uint32_t place, uint8_t byte) {
    if (!in || !passes() || is_protected) return;
    disk->track[track()][place % disk->length[track()]] = byte;
    written = true;
}

uint8_t Disk::take_byte() {
    if (!filled) return 0;
    const uint8_t byte = static_cast<uint8_t>(half ? fifo[0] : fifo[0] >> 8);
    if (half) drop_word();
    half = !half;
    return byte;
}

void Disk::drop_word() {
    if (!filled) return;
    fifo[0] = fifo[1], fifo[1] = fifo[2];
    filled--;
}

}  // namespace rr_chips
