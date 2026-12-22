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

void Drive::reset() {
    requests = mask = control = data_base = rings_base = 0;
    tx = tx_end = rx = rx_end = last_answer = 0;
    subcode_position = 0xC2;
    received = answer_length = answer_index = 0;
    blocks = 0;
    tx_hold = rx_hold = 0;
    light = false;
    command_at = NEVER;
}

uint8_t Drive::read(int offset, bool strobe, int64_t) {
    if (offset == 0x28) {
        if ((control & RX_DMA) || !answer_length) {
            if (strobe) requests &= ~DRIVE_RX;
            return last_answer;
        }
        return strobe ? take_answer() : answer[(size_t)answer_index];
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
        if ((control & SECTOR_READ) && !(before & SECTOR_READ)) requests &= ~DATA_ERROR;
        if (!(control & BLOCK_DMA)) blocks = 0;
    } else if (offset == 0x28 && !(control & TX_DMA)) {
        requests &= ~DRIVE_TX;
        if (can_receive()) receive(value, now + line);
    }
}

void Drive::advance(int64_t now) {
    if (tx_hold) tx_hold--;
    if (rx_hold) rx_hold--;
    if (command_at <= now) execute();
    // The answer goes to its ring until the ring's end, or its own; then the commands leave theirs, one byte per line.
    while ((control & RX_DMA) && !rx_hold && answer_length && rx != rx_end) {
        ram.write(ram.self, rings_base + rx, take_answer());
        rx = (uint8_t)(rx + 1);
        if (rx == rx_end) requests |= RX_DONE;
    }
    if ((control & (TX_DMA | SECTOR_READ)) == TX_DMA && !tx_hold && can_receive() && tx != tx_end) {
        receive(ram.read(ram.self, (rings_base | 0x200) + tx), now);
        tx = (uint8_t)(tx + 1);
        if (tx == tx_end) requests |= TX_DONE;
        if (command_at <= now) execute();
    }
}

void Drive::receive(uint8_t value, int64_t done) {
    // The bytes of each command and its checksum. One the drive does not know with a length of its own is still taken whole, so
    // that its end is never read as another command.
    static constexpr uint8_t LENGTHS[16] = {2, 3, 2, 2, 13, 3, 2, 2, 5, 2, 3, 1, 1, 1, 1, 1};
    command[(size_t)received++] = value;
    if (received == LENGTHS[command[0] & 15]) command_at = done;
    else requests |= DRIVE_TX;
}

void Drive::execute() {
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
    // The tray is empty: what asks for a disc is told there is none.
    switch (code) {
        case 0: answer[0] = tag; finish(1); break;
        case 1: case 2: case 3: status(tag, 0xF9); break;               // stop, pause, go on
        case 4: status(tag, 1); break;                                  // read, play or seek
        case 5:                                                         // the light; bit 7 asks for an answer
            light = command[1] & 1;
            if (command[1] & 0x80) status(tag, light ? 1 : 0);
            else requests |= DRIVE_TX;
            break;
        case 6: answer[0] = tag; finish(15); break;                     // where the head is
        case 7:                                                         // who the drive is; second byte 0: the door is open
            answer[0] = tag;
            std::memcpy(answer.data() + 2, "CHINON  O-658-2 24", 18);
            finish(20);
            break;
    }
}

uint8_t Drive::take_answer() {
    last_answer = answer[(size_t)answer_index++];
    if (answer_index == answer_length) {
        answer_length = answer_index = 0;
        requests = (requests & ~DRIVE_RX) | DRIVE_TX;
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

void Akiko::reset(bool cold) {
    eeprom.reset(cold);
    drive.reset();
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

}
