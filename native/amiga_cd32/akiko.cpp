// Akiko, the Amiga CD32's own chip (see akiko.h). Rewritten in C++ from CopperScreen, Copyright (c) 2026 ilehtoranta, MIT License
// (licenses/copperscreen.md).
#include "akiko.h"

#include <cstring>

namespace rr_cd32 {

// ---- the memory of the saves -----------------------------------------------------------------------------------------------

void Eeprom::reset(bool cold) {
    // A reset of the machine lets go of the two lines. A write already accepted goes on through the CPU's own RESET instruction.
    if (cold) {
        if (ready) commit(ready);
        pending = address = 0;
    } else if (!ready) {
        pending = 0;
    }
    output = 0;
    latch = SCL | SDA;
    scl = host_sda = true;
    pull_low = false;
    phase = Phase::IDLE;
    bits = 0;
}

void Eeprom::load(const uint8_t *bytes) {
    pending = 0;
    ready = 0;
    std::memcpy(contents.data(), bytes, CAPACITY);
    reset(true);
    dirty = false;
}

std::array<uint8_t, Eeprom::CAPACITY> Eeprom::image() const {
    auto copy = contents;
    if (ready) apply(copy);
    return copy;
}

bool Eeprom::apply(std::array<uint8_t, CAPACITY> &to) const {
    bool moved = false;
    const size_t start = (size_t)(address & ~(PAGE - 1));
    for (size_t i = 0; i < PAGE; i++) {
        if (!(pending & (1 << i))) continue;
        moved = moved || to[start + i] != page[i];
        to[start + i] = page[i];
    }
    return moved;
}

void Eeprom::commit(int64_t now) {
    if (!ready || now < ready) return;
    if (apply(contents)) dirty = true;
    pending = 0;
    ready = 0;
}

void Eeprom::lines(int64_t now) {
    commit(now);
    const int released = latch | ~output;               // a line that is not an output is let go: it reads high
    const bool clock = released & SCL, data = released & SDA;
    if (scl && clock && data != host_sda && !pull_low) {
        if (data) {                                     // stop: the page received is written now
            if (pending && !ready) ready = now + write_time;
            phase = Phase::IDLE;
        } else {                                        // start
            if (!ready) pending = 0;
            begin(Phase::CONTROL);
        }
    } else if (clock && !scl) {
        rise(data, now);
    } else if (!clock && scl) {
        fall();
    }
    scl = clock;
    host_sda = data;
}

void Eeprom::rise(bool sda, int64_t now) {
    switch (phase) {
        case Phase::CONTROL: case Phase::ADDRESS: case Phase::WRITE:
            received = (uint8_t)(received << 1 | (sda ? 1 : 0));
            if (++bits == 8) received_byte(now);
            break;
        case Phase::READ:
            if (++bits == 8) {
                address = (address + 1) & (CAPACITY - 1);
                phase = Phase::READ_ACK_SETUP;
            }
            break;
        case Phase::READ_ACK:
            phase = sda ? Phase::IDLE : Phase::READ_CONTINUE;
            break;
        default: break;
    }
}

void Eeprom::fall() {
    switch (phase) {
        case Phase::ACK_SETUP:
            pull_low = ack;
            phase = Phase::ACK;
            break;
        case Phase::ACK:
            begin(after_ack);
            if (phase == Phase::READ) drive_bit();
            break;
        case Phase::READ:
            drive_bit();
            break;
        case Phase::READ_ACK_SETUP:
            pull_low = false;
            phase = Phase::READ_ACK;
            break;
        case Phase::READ_CONTINUE:
            begin(Phase::READ);
            drive_bit();
            break;
        default: break;
    }
}

void Eeprom::received_byte(int64_t now) {
    ack = true;
    switch (phase) {
        case Phase::CONTROL:                            // 1010, two bits of the address, read or write; no answer while it writes
            ack = (received & 0xF8) == 0xA0 && now >= ready;
            if (ack) address = (received & 6) << 7 | (address & 0xFF);
            after_ack = !ack ? Phase::IDLE : (received & 1) ? Phase::READ : Phase::ADDRESS;
            break;
        case Phase::ADDRESS:
            address = (address & 0x300) | received;
            after_ack = Phase::WRITE;
            break;
        default: {
            const int at = address & (PAGE - 1);
            page[(size_t)at] = received;
            pending |= 1 << at;
            address = (address & ~(PAGE - 1)) | ((at + 1) & (PAGE - 1));
            after_ack = Phase::WRITE;
        }
    }
    phase = Phase::ACK_SETUP;
}

// ---- the drive -------------------------------------------------------------------------------------------------------------

static uint8_t byte_of(uint32_t value, int offset) { return (uint8_t)(value >> ((3 - (offset & 3)) * 8)); }
static uint32_t with_byte(uint32_t value, int offset, uint8_t byte) {
    const int shift = (3 - (offset & 3)) * 8;
    return (value & ~(0xFFu << shift)) | (uint32_t)byte << shift;
}

static uint8_t bcd(int value) { return (uint8_t)(value / 10 << 4 | value % 10); }
static void minutes(uint8_t *out, int32_t sectors) {
    out[0] = bcd(sectors / 4500);
    out[1] = bcd(sectors / 75 % 60);
    out[2] = bcd(sectors % 75);
}

const Disc::Track &Disc::track_of(int32_t sector) const {
    const auto &all = tracks();
    size_t at = all.size() - 1;
    while (at && all[at].index0 > sector) at--;
    return all[at];
}

void Drive::mount(Disc *next, int64_t now) {
    disc = next;
    stop_play();
    clear_notices();
    stop_read();
    received = answer_length = answer_index = 0;
    command_at = NEVER;
    blocks = 0;
    requests &= ~(SUBCODE | BLOCK_DONE | DATA_ERROR | DRIVE_RX);
    changed = true;
    notice_at = now + line;
}

void Drive::stop_read() {
    sector_at = NEVER;
    slot = contents = -1;
    subcode_due = false;
}

void Drive::reset(int64_t now) {
    requests = mask = control = data_base = rings_base = 0;
    tx = tx_end = rx = rx_end = last_answer = 0;
    subcode_position = 0xC2;
    received = answer_length = answer_index = 0;
    blocks = 0;
    tx_hold = rx_hold = 0;
    light = false;
    command_at = NEVER;
    last_sector = 0;
    stop_read();
    stop_play();
    clear_notices();
    changed = disc != nullptr;                          // a disc in the tray is announced after every reset
    notice_at = changed ? now + line : NEVER;
}

uint8_t Drive::read(int offset, bool strobe, int64_t now) {
    if (offset == 0x28) {
        if ((control & RX_DMA) || !answer_length) {
            if (strobe) requests &= ~DRIVE_RX;
            return last_answer;
        }
        return strobe ? take_answer(now) : answer[(size_t)answer_index];
    }
    if (offset >= 0x04 && offset <= 0x07) return byte_of(requests, offset);
    if (offset >= 0x08 && offset <= 0x0F) return byte_of(mask, offset);
    if (offset >= 0x10 && offset <= 0x1F) {
        switch (offset & 3) {
            case 0: return subcode_position;
            case 1: return tx;
            case 2: return rx;
            default: return 0;
        }
    }
    if (offset == 0x20 || offset == 0x21) return (uint8_t)(offset == 0x20 ? blocks >> 8 : blocks);
    if (offset >= 0x24 && offset <= 0x27) return byte_of(control, offset);
    return 0;
}

void Drive::write(int offset, uint8_t value, int64_t now) {
    if (offset == 0x08) {
        mask = (uint32_t)value << 24;
    } else if (offset >= 0x10 && offset <= 0x13) {
        data_base = with_byte(data_base, offset, value) & 0x00FFF000;
    } else if (offset >= 0x14 && offset <= 0x17) {
        rings_base = with_byte(rings_base, offset, value) & 0x00FFFC00;
    } else if (offset == 0x18) {
        requests &= ~SUBCODE;
    } else if (offset == 0x1D) {                        // the end of the commands: the comparison waits three lines
        tx_end = value;
        tx_hold = 3;
        requests &= ~TX_DONE;
    } else if (offset == 0x1F) {
        rx_end = value;
        rx_hold = 3;
        requests &= ~RX_DONE;
    } else if (offset == 0x20 || offset == 0x21) {
        if (control & BLOCK_DMA) blocks |= (uint16_t)(value << (offset == 0x20 ? 8 : 0));
        requests &= ~BLOCK_DONE;
    } else if (offset >= 0x24 && offset <= 0x27) {
        const uint32_t before = control;
        control = with_byte(control, offset, value) & 0xFF800000;
        if ((control & SECTOR_READ) && !(before & SECTOR_READ)) {
            counter = 0;
            requests &= ~DATA_ERROR;
        }
        if (!(control & BLOCK_DMA)) blocks = 0;
        if (((control ^ before) & SUBCODE) && !subcode_sent) {          // the subcode is wanted, or no more, until its first word goes
            const bool wanted = control & SUBCODE;
            if (!wanted) subcode_due = false;
            if (slot >= 0) {
                with_subcode = wanted;
                if (wanted) prepare_subcode(last_sector);
                else if (sent == Disc::RAW + TAIL) block_done();
            }
        }
    } else if (offset == 0x28 && !(control & TX_DMA)) {
        requests &= ~DRIVE_TX;
        if (can_receive()) receive(value, now + line);
    }
}

void Drive::advance(int64_t now) {
    sound.run(now, paused, heard_outside);              // what was played until now, before a command or a sector changes it
    if (tx_hold) tx_hold--;
    // An end written where the ring already stands is reached at once. A driver that left before an answer came (Cannon Fodder)
    // writes the same end again when it returns, and waits for this notice to find the byte.
    if (rx_hold && !--rx_hold && rx == rx_end && (control & RX_DMA)) requests |= RX_DONE;
    if (command_at <= now) execute(now);
    if (notice_at <= now) notice(now);
    if (sector_at <= now) accept_sector();
    if (sound_at <= now) play_sector(now);
    // The answer goes to its ring until the ring's end, or its own; then the commands leave theirs, one byte per line.
    while ((control & RX_DMA) && !rx_hold && answer_length && rx != rx_end) {
        ram.write(ram.self, rings_base + rx, take_answer(now));
        rx = (uint8_t)(rx + 1);
        if (rx == rx_end) requests |= RX_DONE;
    }
    if ((control & (TX_DMA | SECTOR_READ)) == TX_DMA && !tx_hold && can_receive() && tx != tx_end) {
        receive(ram.read(ram.self, (rings_base | 0x200) + tx), now);
        tx = (uint8_t)(tx + 1);
        if (tx == tx_end) requests |= TX_DONE;
        if (command_at <= now) execute(now);
    }
    // A block of the disc shares the memory with everything else: a part of it per line. (The processor is not slowed down by it.)
    for (int words = WORDS_PER_LINE; words && (slot >= 0 || subcode_due); words--) transfer();
}

void Drive::receive(uint8_t value, int64_t done) {
    // The bytes of each command and its checksum. One the drive does not know with a length of its own is still taken whole, so
    // that its end is never read as another command.
    static constexpr uint8_t LENGTHS[16] = {2, 3, 2, 2, 13, 3, 2, 2, 5, 2, 3, 1, 1, 1, 1, 1};
    command[(size_t)received++] = value;
    if (received == LENGTHS[command[0] & 15]) command_at = done;
    else requests |= DRIVE_TX;
}

void Drive::execute(int64_t now) {
    command_at = NEVER;
    if (trace) trace(trace_self, false, command.data(), received);
    answer.fill(0);
    const uint8_t tag = command[0];
    const int code = tag & 15;
    uint8_t sum = 0;
    for (int i = 0; i < received; i++) sum = (uint8_t)(sum + command[(size_t)i]);
    received = 0;
    if (code > 7 || sum != 0xFF) {
        status((uint8_t)((tag & 0xF0) | 5), code > 7 ? 0x81 : 0x89);
        return;
    }
    switch (code) {
        case 0: answer[0] = tag; finish(1); break;
        case 1:                                                         // stop
            stop_read();
            stop_play();
            clear_notices();
            status(tag, disc ? 0 : 0xF9);
            break;
        case 2:                                                         // pause; the disc's index stops too
            notice_at = NEVER;
            contents = -1;
            if (playing && !paused) {
                paused = true;
                paused_at = now;
            }
            status(tag, state());
            break;
        case 3:                                                         // go on
            if (paused) {
                if (sound_at != NEVER) sound_at += now - paused_at;
                paused = false;
            }
            status(tag, state());
            break;
        case 4: read_or_play(tag, now); break;
        case 5:                                                         // the light; bit 7 asks for an answer
            light = command[1] & 1;
            if (command[1] & 0x80) status(tag, light ? 1 : 0);
            else requests |= DRIVE_TX;
            break;
        case 6:                                                         // where the sound is
            answer[0] = tag;
            if (disc && playing && heard) position(answer.data() + 3, sound_sector - 1);
            finish(15);
            break;
        case 7:                                                         // who the drive is; second byte 0: the door is open
            answer[0] = tag;
            answer[1] = disc ? 1 : 0;
            std::memcpy(answer.data() + 2, "CHINON  O-658-2 24", 18);
            finish(20);
            break;
    }
}

int32_t Drive::place(int at) const {
    auto number = [&](int i) { return (command[(size_t)i] >> 4) * 10 + (command[(size_t)i] & 15); };
    return number(at) * 4500 + number(at + 1) * 75 + number(at + 2) - 150;
}

// How many sectors go by while the head travels: CopperScreen's table, from the times of a real drive on a PAL console.
static int travel(int distance, int rate) {
    struct Leg { int from, to, ms, to_ms; };
    static constexpr Leg LEGS[] = {{100, 500, 67, 240}, {500, 1000, 240, 354}, {1000, 10000, 354, 566}, {10000, 100000, 566, 1010}, {100000, 200000, 1010, 1352}};
    if (distance < 100) return 1;
    int ms = 1352;
    for (const Leg &leg : LEGS)
        if (distance < leg.to) { ms = leg.ms + (int)((int64_t)(distance - leg.from) * (leg.to_ms - leg.ms) / (leg.to - leg.from)); break; }
    return (ms * rate + 500) / 1000;
}

void Drive::read_or_play(uint8_t tag, int64_t now) {
    if (!disc) { status(tag, 1); return; }
    const int32_t from = place(1);
    stop_play();
    clear_notices();
    if (command[7] & 0x80) {                                            // read data, at one speed or two
        stop_read();
        if (!disc->holds(from, false)) { status(tag, 0xA1); return; }
        rate = command[8] & 0x40 ? 150 : 75;
        const int64_t first = now * rate / second + travel(from > last_sector ? from - last_sector : last_sector - from, rate) + 1;
        sector = from;
        counter = 0;
        sector_at = first * second / rate;
        sector_rest = first * second % rate;
        status(tag, 2);
    } else if (from < 0) {                                              // the lead-in: the disc's index
        stop_read();
        contents = 0;
        notice_at = now + second / 75;
        status(tag, 0);
    } else if (disc->holds(from, true)) {                               // play
        stop_read();
        const int32_t to = place(4);
        playing = true;
        sound_sector = from;
        sound_end = to > from && to < disc->sectors() ? to : disc->sectors();
        sound_rest = 0;
        // The head has to get there, as for data: the answer comes at once, the notice with the first sector.
        sound_at = now + line + travel(from > last_sector ? from - last_sector : last_sector - from, 75) * (second / 75);
        status(tag, 0x42);
    } else {
        status(tag, 0xA9);
    }
}

// What the drive says without being asked, one packet at a time, once the last answer has been taken.
void Drive::notice(int64_t now) {
    notice_at = NEVER;
    if (answer_length) return;                                          // take_answer comes back to it
    answer.fill(0);
    if (changed) {
        changed = false;
        status(0x0A, disc ? 1 : 0);
    } else if (start_notice) {
        start_notice = false;
        status(4, 0x0B);
    } else if (end_notice) {
        const uint8_t how = end_notice;
        end_notice = 0;
        status(4, how);
    } else if (contents >= 0) {
        contents_entry(now);
    }
}

void Drive::tell(uint8_t what, int64_t now) {
    if (what == 0x0B) start_notice = true;
    else end_notice = what;
    if (!answer_length) notice_at = now + line;
}

// The index of the disc, as its lead-in holds it: the first track, the last, the lead-out, then every track, each said three times.
void Drive::contents_entry(int64_t now) {
    const auto &tracks = disc->tracks();
    const int point = contents / 3;
    const Disc::Track &track = point == 0 ? tracks.front() : point < 3 ? tracks.back() : tracks[(size_t)(point - 3)];
    answer[0] = 6;
    answer[1] = 0x0A;
    answer[3] = track.audio ? 0x01 : 0x41;
    answer[5] = point < 3 ? (uint8_t)(0xA0 + point) : bcd(track.number);
    answer[6] = 0x99;
    answer[7] = 0x24;
    answer[8] = bcd(contents % 100);
    if (point < 2) answer[10] = bcd(track.number);
    else minutes(answer.data() + 10, (point == 2 ? disc->sectors() : track.start) + 150);
    finish(15);
    if (++contents >= (3 + (int)tracks.size()) * 3) contents = -1;
    else notice_at = now + second / 75;
}

// A sector has gone by under the head. Without a free block to put it in, it is not read and the drive waits for the next turn.
void Drive::accept_sector() {
    if (!disc) { sector_at = NEVER; return; }
    const int64_t ticks = second + sector_rest;
    sector_at += ticks / rate;
    sector_rest = ticks % rate;
    if (!blocks || slot >= 0 || (control & (BLOCK_DMA | SECTOR_READ)) != (BLOCK_DMA | SECTOR_READ)) return;
    if (!disc->holds(sector, false) || !disc->read(sector, raw.data())) {
        requests |= BLOCK_DONE | DATA_ERROR;            // the error alone would wake nobody
        sector_at = NEVER;
        return;
    }
    for (slot = 15; !(blocks & 1 << slot); slot--) {}
    block_base = data_base + (uint32_t)(slot * BLOCK);
    subcode_base = rings_base | 0x100;
    sent = subcode_sent = 0;
    raw[0] = raw[1] = raw[2] = 0;                       // the count of the sectors of this read takes the place of the sync's start
    raw[3] = (uint8_t)(counter++ & 31);
    with_subcode = control & SUBCODE;
    if (with_subcode) prepare_subcode(sector);
    last_sector = sector++;
}

void Drive::transfer() {
    auto word = [&](uint32_t at, uint8_t high, uint8_t low) { ram.write(ram.self, at, high); ram.write(ram.self, at + 1, low); };
    if (slot >= 0 && sent < Disc::RAW) {
        word(block_base + (uint32_t)sent, raw[(size_t)sent], raw[(size_t)sent + 1]);
        sent += 2;
    } else if (slot >= 0 && sent < Disc::RAW + TAIL) {
        word(block_base + 0xC00 + (uint32_t)(sent - Disc::RAW), 0, 0);
        sent += 2;
    } else {
        const uint32_t buffer = subcode_position >= 128 ? 0 : 128;      // two buffers in turn
        word(subcode_base + buffer + (uint32_t)subcode_sent, subcode[(size_t)subcode_sent], subcode[(size_t)subcode_sent + 1]);
        subcode_sent += 2;
        if (subcode_sent == SUBCODE_BYTES) {
            subcode_position = (uint8_t)(buffer + SUBCODE_BYTES);
            requests |= SUBCODE;
            subcode_due = false;
        }
    }
    if (slot >= 0 && sent == Disc::RAW + TAIL && (!with_subcode || subcode_sent == SUBCODE_BYTES)) block_done();
}

void Drive::block_done() {
    blocks &= (uint16_t)~(1 << slot);
    requests |= BLOCK_DONE;
    slot = -1;
    subcode_sent = 0;
}

void Drive::play_sector(int64_t now) {
    if (paused) return;
    const bool ended = sound_sector >= sound_end;
    if (ended || !disc->holds(sound_sector, true) || !disc->read(sound_sector, music.data())) {
        end_play();                                     // the last samples are still on their way
        tell(ended ? 1 : 0x81, now);
        return;
    }
    sound.load(music.data());
    if (!heard) tell(0x0B, now);
    heard = true;
    if ((control & SUBCODE) && !subcode_due) {
        subcode_base = rings_base | 0x100;
        subcode_sent = 0;
        prepare_subcode(sound_sector);
        subcode_due = true;
    }
    last_sector = sound_sector++;
    const int64_t ticks = second + sound_rest;
    sound_at += ticks / 75;
    sound_rest = ticks % 75;
}

// The Q channel's ten bytes: the kind of the track, its number, its index, the time inside it and on the disc.
void Drive::position(uint8_t *q, int32_t at) const {
    const Disc::Track &track = disc->track_of(at);
    q[0] = track.audio ? 0x01 : 0x41;
    q[1] = bcd(track.number);
    q[2] = at >= track.start ? 1 : 0;
    minutes(q + 3, at >= track.start ? at - track.start : track.start - at);
    q[6] = 0;
    minutes(q + 7, at + 150);
}

void Drive::prepare_subcode(int32_t at) {
    uint8_t q[12];
    position(q, at);
    uint16_t crc = 0;
    for (int i = 0; i < 10; i++) {
        crc = (uint16_t)(crc ^ q[i] << 8);
        for (int bit = 0; bit < 8; bit++) crc = (uint16_t)(crc << 1 ^ (crc & 0x8000 ? 0x1021 : 0));
    }
    q[10] = (uint8_t)(~crc >> 8);
    q[11] = (uint8_t)~crc;
    for (int i = 0; i < 96; i++) subcode[(size_t)i] = q[i / 8] & (0x80 >> i % 8) ? 0x40 : 0;
    subcode[96] = subcode[97] = 0xFF;
    subcode[98] = subcode[99] = 0;
}

uint8_t Drive::take_answer(int64_t now) {
    last_answer = answer[(size_t)answer_index++];
    if (answer_index == answer_length) {
        answer_length = answer_index = 0;
        requests = (requests & ~DRIVE_RX) | DRIVE_TX;
        if (notice_at == NEVER && (changed || start_notice || end_notice || contents >= 0)) notice_at = now + line;
    }
    return last_answer;
}

void Drive::finish(int length) {
    uint8_t checksum = 0xFF;
    for (int i = 0; i < length; i++) checksum = (uint8_t)(checksum - answer[(size_t)i]);
    answer[(size_t)length] = checksum;
    answer_length = length + 1;
    answer_index = 0;
    requests |= DRIVE_RX;
    if (trace) trace(trace_self, true, answer.data(), answer_length);
}

// ---- the registers ---------------------------------------------------------------------------------------------------------

void Akiko::reset(bool cold, int64_t now) {
    eeprom.reset(cold);
    drive.reset(now);
    chunky.fill(0);
    planes.fill(0);
    write_index = read_index = 0;
    to_convert = false;
}

uint32_t Akiko::plane_of(int plane) const {
    uint32_t out = 0;
    for (uint32_t four : chunky)
        for (int shift = 24 + plane; shift >= plane; shift -= 8) out = out << 1 | (four >> shift & 1);
    return out;
}

uint8_t Akiko::lane(int offset, int64_t now, bool strobe) {
    static constexpr uint8_t ID[4] = {0xC0, 0xCA, 0xCA, 0xFE};
    if (offset < 0x04) return ID[offset];
    if (offset < 0x30) return drive.read(offset, strobe, now);
    if (offset == 0x30) return eeprom.pins();
    if (offset == 0x32) return eeprom.direction();
    if (offset >= 0x38 && offset < 0x3C) return byte_of(planes[(size_t)read_index], offset);
    return 0;
}

uint32_t Akiko::read(uint32_t address, int size, int64_t now, bool strobe) {
    if (address & 0x8000) return 0;
    const int offset = (int)(address & 0x3F);
    const bool converter = offset >= 0x38 && offset < 0x3C;
    if (converter && to_convert) {
        if (!strobe) {                                  // a look in the middle of a conversion does not end it
            uint32_t out = 0;
            const uint32_t first = plane_of(0);
            for (int i = 0; i < size; i++) out = out << 8 | (offset + i < 0x3C ? byte_of(first, offset + i) : 0u);
            return out;
        }
        for (int plane = 0; plane < 8; plane++) planes[(size_t)plane] = plane_of(plane);
        to_convert = false;
        read_index = 0;
    }
    if (converter && strobe) write_index = 0;
    uint32_t out = 0;
    for (int i = 0; i < size; i++) out = out << 8 | lane((offset + i) & 0x3F, now, strobe);
    // The registers repeat every 64 bytes, but only the converter's own address moves to the next plane.
    if (strobe && (address & 0xFFFF) >= 0x38 && (address & 0xFFFF) < 0x3C) read_index = (read_index + 1) & 7;
    return out;
}

void Akiko::write(uint32_t address, int size, uint32_t value, int64_t now) {
    if (address & 0x8000) return;
    if ((address & 0x3F) == 0x30 && size == 4) {
        eeprom.write_both((uint8_t)(value >> 24), (uint8_t)(value >> 8), now);
        return;
    }
    for (int i = size - 1; i >= 0; i--, value >>= 8) {
        const int offset = (int)((address + (uint32_t)i) & 0x3F);
        const uint8_t byte = (uint8_t)value;
        if (offset < 0x30) {
            drive.write(offset, byte, now);
        } else if (offset == 0x30) {
            eeprom.write_pins(byte, now);
        } else if (offset == 0x32) {
            eeprom.write_direction(byte, now);
        } else if (offset >= 0x38 && offset < 0x3C) {
            if (offset == 0x3B) chunky[(size_t)write_index] = 0;
            chunky[(size_t)write_index] |= (uint32_t)byte << (8 * (0x3B - offset));
            if (offset == 0x38) write_index = (write_index + 1) & 7;
            to_convert = true;
        }
    }
}

size_t Akiko::state_size() { return sizeof(Akiko); }

void Akiko::save(uint8_t *out) const {
    static_assert(std::is_trivially_copyable_v<Akiko>, "Akiko's state is copied as it is");
    Akiko copy = *this;
    copy.drive.disc = nullptr;
    copy.drive.ram = {};
    copy.drive.trace = nullptr;
    copy.drive.trace_self = nullptr;
    std::memcpy(out, &copy, sizeof copy);
}

void Akiko::load(const uint8_t *in, bool mounted, Disc *disc) {
    const Memory ram = drive.ram;
    const auto trace = drive.trace;
    void *const trace_self = drive.trace_self;
    std::memcpy((void *)this, in, sizeof *this);
    drive.disc = mounted ? disc : nullptr;
    drive.ram = ram;
    drive.trace = trace;
    drive.trace_self = trace_self;
}

}
