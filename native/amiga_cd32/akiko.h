/* Akiko, the Amiga CD32's own chip: its registers at $B80000, the chunky-to-planar converter, the 1 KiB memory of the saves (an I2C
 * EEPROM) and the controller of the CD drive.
 *
 * Rewritten in C++ from CopperScreen (commit 6387b164f97dc8935fe48cf42c1f1b57ec64cc8b: LightweightAkiko.cs, LightweightAkikoCd.cs and
 * LightweightCd32Eeprom.cs), Copyright (c) 2026 ilehtoranta, MIT License: licenses/copperscreen.md. The C++ version is MIT too.
 *
 * It knows nothing of the emulator around it: the host gives the time (`now`, in clocks of `clock_hz`) with every call and the memory
 * through two functions, calls `advance` once per line, and holds the level 2 interrupt while `irq()` is true. The whole state is
 * plain data. This version has the drive with its tray empty; reading discs comes with the next step (docs/AMIGA_CD32.md). */
#ifndef RR_AKIKO_H
#define RR_AKIKO_H
#include <array>
#include <cstddef>
#include <cstdint>

namespace rr_cd32 {

constexpr int64_t NEVER = INT64_MAX;

/* A 24C08: 1,024 bytes, pages of 16, written 5 ms after the stop condition. SDA is an open drain: either side can hold it low. */
class Eeprom {
public:
    static constexpr int CAPACITY = 1024, PAGE = 16;
    explicit Eeprom(int64_t clock_hz) : write_time(clock_hz / 200) { reset(true); }

    void reset(bool cold);
    void load(const uint8_t *bytes);                    /* CAPACITY bytes: a save file's */
    std::array<uint8_t, CAPACITY> image() const;        /* what to keep: a write already accepted is in it */
    bool changed() const { return dirty || ready != 0; }
    void saved() { if (!ready) dirty = false; }

    uint8_t pins() const { return (uint8_t)((scl ? SCL : 0) | (host_sda && !pull_low ? SDA : 0)); }
    uint8_t direction() const { return output; }
    void write_pins(uint8_t value, int64_t now) { latch = value; lines(now); }
    void write_direction(uint8_t value, int64_t now) { output = value & (SCL | SDA); lines(now); }
    /* Both registers in one access of the CPU: the two lines move together, no false stop condition between them. */
    void write_both(uint8_t value, uint8_t directions, int64_t now) { latch = value; write_direction(directions, now); }
    void commit(int64_t now);

private:
    static constexpr int SCL = 0x80, SDA = 0x40;
    enum class Phase : uint8_t { IDLE, CONTROL, ADDRESS, WRITE, ACK_SETUP, ACK, READ, READ_ACK_SETUP, READ_ACK, READ_CONTINUE };
    void lines(int64_t now);
    void rise(bool sda, int64_t now);
    void fall();
    void received_byte(int64_t now);
    void begin(Phase next) { phase = next; bits = 0; received = 0; pull_low = false; }
    void drive_bit() { pull_low = !(contents[(size_t)address] & (0x80 >> bits)); }
    bool apply(std::array<uint8_t, CAPACITY> &to) const;

    int64_t write_time;
    std::array<uint8_t, CAPACITY> contents{};
    std::array<uint8_t, PAGE> page{};
    int64_t ready = 0;                                  /* when the write under way ends, 0: none */
    int pending = 0, address = 0, bits = 0;             /* pending: one bit per byte of `page` */
    uint8_t output = 0, latch = 0, received = 0;
    bool scl = true, host_sda = true, pull_low = false, ack = false, dirty = false;
    Phase phase = Phase::IDLE, after_ack = Phase::IDLE;
};

/* The memory the drive's controller reads and writes by itself (its two rings of commands and answers, in chip RAM). */
struct Memory {
    void *self = nullptr;
    uint8_t (*read)(void *self, uint32_t address) = nullptr;
    void (*write)(void *self, uint32_t address, uint8_t value) = nullptr;
};

/* The controller of the drive: bytes go to the drive's own processor and come back, by the CPU ($28) or by itself through the rings. */
class Drive {
public:
    Drive(int64_t clock_hz, int64_t line_clocks, Memory memory) : second(clock_hz), line(line_clocks), ram(memory) { reset(); }

    void reset();
    uint8_t read(int offset, bool strobe, int64_t now);
    void write(int offset, uint8_t value, int64_t now);
    void advance(int64_t now);                          /* once per line */
    bool irq() const { return (mask & requests) != 0; }
    bool led() const { return light; }
    bool ntsc_clock() const { return (control & 0x00800000) != 0; }

    /* A trace of the packets, for the reference tool: the bytes and whether they come from the drive. */
    void (*trace)(void *self, bool from_drive, const uint8_t *bytes, int count) = nullptr;
    void *trace_self = nullptr;

private:
    static constexpr uint32_t SUBCODE = 0x80000000, DRIVE_TX = 0x40000000, DRIVE_RX = 0x20000000, RX_DONE = 0x10000000,
                              TX_DONE = 0x08000000, BLOCK_DONE = 0x04000000, DATA_ERROR = 0x02000000;
    static constexpr uint32_t TX_DMA = 0x40000000, RX_DMA = 0x20000000, BLOCK_DMA = 0x08000000, SECTOR_READ = 0x04000000;
    bool can_receive() const { return command_at == NEVER && !answer_length; }
    void receive(uint8_t value, int64_t done);
    void execute();
    uint8_t take_answer();
    void status(uint8_t tag, uint8_t value) { answer[0] = tag; answer[1] = value; finish(2); }
    void finish(int length);

    int64_t second, line;
    Memory ram;
    std::array<uint8_t, 13> command{};
    std::array<uint8_t, 21> answer{};
    uint32_t requests = 0, mask = 0, control = 0, data_base = 0, rings_base = 0;
    int64_t command_at = NEVER;
    uint16_t blocks = 0;
    uint8_t tx = 0, tx_end = 0, rx = 0, rx_end = 0, subcode_position = 0, last_answer = 0;
    int received = 0, answer_length = 0, answer_index = 0, tx_hold = 0, rx_hold = 0;
    bool light = false;
};

class Akiko {
public:
    static constexpr uint32_t BASE = 0x00B80000;
    Akiko(int64_t clock_hz, int64_t line_clocks, Memory memory) : eeprom(clock_hz), drive(clock_hz, line_clocks, memory) { reset(true); }

    void reset(bool cold);
    /* An access of the CPU: `size` is 1, 2 or 4 bytes. A read with `strobe` false only looks (a debugger's): it changes nothing. */
    uint32_t read(uint32_t address, int size, int64_t now, bool strobe = true);
    void write(uint32_t address, int size, uint32_t value, int64_t now);
    void advance(int64_t now) { eeprom.commit(now); drive.advance(now); }
    bool irq() const { return drive.irq(); }

    Eeprom eeprom;
    Drive drive;

private:
    uint8_t lane(int offset, int64_t now, bool strobe);
    uint32_t plane_of(int plane) const;

    /* The converter: 32 pixels of 8 bits go in as eight long words, the same pixels come out as eight bitplanes. */
    std::array<uint32_t, 8> chunky{}, planes{};
    int write_index = 0, read_index = 0;
    bool to_convert = false;
};

}
#endif
