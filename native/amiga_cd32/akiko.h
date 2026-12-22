/* Akiko, the Amiga CD32's own chip: its registers at $B80000, the chunky-to-planar converter, the 1 KiB memory of the saves (an I2C
 * EEPROM) and the controller of the CD drive.
 *
 * Rewritten in C++ from CopperScreen (commit 6387b164f97dc8935fe48cf42c1f1b57ec64cc8b: LightweightAkiko.cs, LightweightAkikoCd.cs and
 * LightweightCd32Eeprom.cs), Copyright (c) 2026 ilehtoranta, MIT License: licenses/copperscreen.md. The C++ version is MIT too.
 *
 * It knows nothing of the emulator around it: the host gives the time (`now`, in clocks of `clock_hz`) with every call and the memory
 * through two functions, calls `advance` once per line, and holds the level 2 interrupt while `irq()` is true. The whole state is
 * plain data, the disc apart. The drive reads data tracks and plays the tracks of sound, which `drive.sound` gives
 * to the host (cd32_sound.h). */
#ifndef RR_AKIKO_H
#define RR_AKIKO_H
#include "cd32_sound.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <vector>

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

/* A disc, as the drive sees it. Sectors count from 0, which is 00:02:00. */
class Disc {
public:
    static constexpr int RAW = 2352;
    struct Track { int number; int32_t index0, start; bool audio; };
    virtual ~Disc() = default;
    virtual const std::vector<Track> &tracks() const = 0;       /* at least one, in order */
    virtual int32_t sectors() const = 0;                        /* the lead-out's place */
    /* The RAW bytes of a sector, a data one with its sync and its header; false when it cannot be read. */
    virtual bool read(int32_t sector, uint8_t *raw) = 0;

    const Track &track_of(int32_t sector) const;                /* the last one that begins before it, its pregap included */
    bool holds(int32_t sector, bool audio) const { return sector >= 0 && sector < sectors() && track_of(sector).audio == audio; }
};

/* The controller of the drive: bytes go to the drive's own processor and come back, by the CPU ($28) or by itself through the rings. */
class Drive {
public:
    Drive(int64_t clock_hz, int64_t line_clocks, Memory memory) : sound(clock_hz), second(clock_hz), line(line_clocks), ram(memory) { reset(0); }

    void reset(int64_t now);
    void mount(Disc *disc, int64_t now);                /* the host's, which outlives it in the drive; null: the tray is empty */
    uint8_t read(int offset, bool strobe, int64_t now);
    void write(int offset, uint8_t value, int64_t now);
    void advance(int64_t now);                          /* once per line */
    bool irq() const { return (mask & requests) != 0; }
    bool led() const { return light; }
    Disc *mounted() const { return disc; }
    void hear(bool on) { heard_outside = on; }          /* the mute of the sound, a pin of the machine's and not of the drive's */
    bool heard_now() const { return playing && !paused && heard && heard_outside; }
    bool ntsc_clock() const { return (control & 0x00800000) != 0; }

    CdSound sound;

    /* A trace of the packets, for the reference tool: the bytes and whether they come from the drive. */
    void (*trace)(void *self, bool from_drive, const uint8_t *bytes, int count) = nullptr;
    void *trace_self = nullptr;

private:
    friend class Akiko;
    static constexpr int BLOCK = 4096, TAIL = 146, SUBCODE_BYTES = 100, WORDS_PER_LINE = 96;
    static constexpr uint32_t SUBCODE = 0x80000000, DRIVE_TX = 0x40000000, DRIVE_RX = 0x20000000, RX_DONE = 0x10000000,
                              TX_DONE = 0x08000000, BLOCK_DONE = 0x04000000, DATA_ERROR = 0x02000000;
    static constexpr uint32_t TX_DMA = 0x40000000, RX_DMA = 0x20000000, BLOCK_DMA = 0x08000000, SECTOR_READ = 0x04000000;
    bool can_receive() const { return command_at == NEVER && !answer_length; }
    void receive(uint8_t value, int64_t done);
    void execute(int64_t now);
    void read_or_play(uint8_t tag, int64_t now);
    void notice(int64_t now);
    void contents_entry(int64_t now);
    int32_t place(int at) const;
    uint8_t take_answer(int64_t now);
    uint8_t state() const { return !disc ? 0xF9 : playing ? 9 : 1; }
    void stop_read();
    void end_play() { sound_at = NEVER; playing = paused = heard = false; }
    void stop_play() { end_play(); sound.stop(); }
    void clear_notices() { start_notice = false; end_notice = 0; }
    void tell(uint8_t what, int64_t now);
    void accept_sector();
    void play_sector(int64_t now);
    void transfer();
    void block_done();
    void position(uint8_t *q, int32_t sector) const;
    void prepare_subcode(int32_t sector);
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

    Disc *disc = nullptr;
    std::array<uint8_t, Disc::RAW> raw{}, music{};
    std::array<uint8_t, SUBCODE_BYTES> subcode{};
    int64_t notice_at = NEVER, sector_at = NEVER, sound_at = NEVER, paused_at = 0;     /* when the next of each is due */
    int64_t sector_rest = 0, sound_rest = 0;                                           /* what the division by the rate left */
    int32_t sector = 0, last_sector = 0, sound_sector = 0, sound_end = 0;
    int rate = 75, counter = 0, contents = -1;          /* counter: of the sectors of this read; contents: the next packet of the disc's index */
    int slot = -1, sent = 0, subcode_sent = 0;          /* the block under way (-1: none) and the bytes of it already in memory */
    uint32_t block_base = 0, subcode_base = 0;
    bool changed = false, start_notice = false, playing = false, paused = false, heard = false, with_subcode = false, subcode_due = false, heard_outside = true;
    uint8_t end_notice = 0;
};

class Akiko {
public:
    static constexpr uint32_t BASE = 0x00B80000;
    Akiko(int64_t clock_hz, int64_t line_clocks, Memory memory) : eeprom(clock_hz), drive(clock_hz, line_clocks, memory) { reset(true, 0); }

    void reset(bool cold, int64_t now);
    /* An access of the CPU: `size` is 1, 2 or 4 bytes. A read with `strobe` false only looks (a debugger's): it changes nothing. */
    uint32_t read(uint32_t address, int size, int64_t now, bool strobe = true);
    void write(uint32_t address, int size, uint32_t value, int64_t now);
    void advance(int64_t now) { eeprom.commit(now); drive.advance(now); }
    bool irq() const { return drive.irq(); }

    /* The whole state as bytes of this build, for a quick state: what belongs to the host (the disc, the memory, the trace) is left out
     * of a save and kept by a load; `mounted` says whether the saved drive held the disc. */
    static size_t state_size();
    void save(uint8_t *out) const;
    void load(const uint8_t *in, bool mounted, Disc *disc);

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
