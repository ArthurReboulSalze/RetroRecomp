// The CDTV as a model of the CD machines (../amiga_cd32/cd_board.h): an Amiga 500 with 1 MiB of chip RAM, its drive (cr511.h) behind a DMAC
// and a 6525, 2 KiB of memory a battery keeps, and no memory card. Original Retro-Recomp code, MIT.
//
// The registers of the DMAC are those of the A2091 (NetBSD's atzscreg.h). How the CDTV ties the three chips together was read from what its own
// cdtv.device (35.9) does with them and from the service manual's memory map, never from another emulator:
//   +$40 ISTR, +$42 CNTR, +$80 WTC, +$84 ACR, +$E0 start, +$E2 stop, +$E4 clear the interrupt, +$E8 flush     the DMAC
//   +$A1 the port of the drive     +$B1 and every second byte: the 6525
//   port B: 0 the drive's command line, 1 its enable line (both low when active), 5 data, 6 clock and 7 latch of the converter's attenuator
//   port C: 1 a sector went by, 2 the drive's status changed, 3 a byte of its answer is ready (all falling)
// The 6525 and the DMAC ask for the same level 2 interrupt: cdtv.device goes on hearing the first with the second's interrupt switched off.
#include "cr511.h"
#include "tpi6525.h"

#include <algorithm>
#include <array>
#include <cstring>
#include <type_traits>

namespace rr_cdtv {

using namespace rr_cd32;

class CdtvBoard final : public Board {
public:
    CdtvBoard(int64_t clock_hz, int64_t line_clocks, Memory memory) : ram(memory), s(clock_hz, line_clocks) { s.drive.reset(0); wire(0); }

    uint32_t read(uint32_t address, int size, int64_t now, bool strobe) override {
        uint32_t out = 0;
        for (int i = 0; i < size; i++) out = out << 8 | byte(address + (uint32_t)i, now, strobe);
        return out;
    }
    void write(uint32_t address, int size, uint32_t value, int64_t now) override {
        // The registers that act do so once for a whole word.
        for (int i = 0; i < size; i++) put(address + (uint32_t)i, (uint8_t)(value >> 8 * (size - 1 - i)), now);
        if (mine(address)) act((int)(address & 0xFE), now);
    }
    void line(int64_t now, bool) override {
        s.drive.advance(now);
        if (s.drive.frame()) { s.tpi.line(1, true); s.tpi.line(1, false); }
        transfer(now);
        wire(now);
    }
    bool irq() const override { return s.tpi.irq() || ((s.control & INTEN) && s.done); }
    void reset(int64_t now) override {
        s.tpi.reset();
        s.control = 0;
        s.done = s.running = s.hidden = false;
        s.base = 0;
        s.drive.select(false, false);
        s.drive.reset(now);
        s.shift = 0;
        s.drive.volume(0);
        wire(now);
    }
    void insert(Disc *disc, int64_t now) override { s.drive.mount(disc, now); wire(now); }
    bool mounted() const override { return s.drive.mounted() != nullptr; }
    CdSound &sound() override { return s.drive.sound; }
    bool playing() const override { return s.drive.heard(); }
    std::vector<uint8_t> saves() const override { return {s.bookmarks.begin(), s.bookmarks.end()}; }
    void load_saves(const uint8_t *bytes) override { std::copy_n(bytes, s.bookmarks.size(), s.bookmarks.begin()); }

    size_t state_size() const override { return sizeof(State); }
    void save(uint8_t *out) const override {
        static_assert(std::is_trivially_copyable_v<State>, "the board's state is copied as it is");
        State copy = s;
        copy.drive.disc = nullptr;
        copy.drive.trace = nullptr;
        copy.drive.trace_self = nullptr;
        std::memcpy(out, &copy, sizeof copy);
    }
    void load(const uint8_t *in, bool mounted, Disc *disc) override {
        const Board::Trace trace = s.drive.trace;
        void *const trace_self = s.drive.trace_self;
        std::memcpy((void *)&s, in, sizeof s);
        s.drive.disc = mounted ? disc : nullptr;
        s.drive.trace = trace;
        s.drive.trace_self = trace_self;
    }
    void trace(void *self, Trace each) override { s.drive.trace_self = self; s.drive.trace = each; }

private:
    static constexpr uint32_t BOOKMARKS = 0xDC8000, AUTOCONFIG = 0xE80000;
    static constexpr uint8_t TCEN = 0x80, PREST = 0x40, INTEN = 0x10;
    static constexpr int WORDS_PER_LINE = 64;           // of the disc's data into the memory; the processor is not slowed down by it

    bool mine(uint32_t address) const { return s.base && address >> 16 == s.base; }

    // What the board says of itself to expansion.library: 64 KiB, no memory, product 3 of maker 514 (cdtv.device looks for these). Two
    // half bytes per byte, all but the first pair inverted.
    static uint8_t autoconfig(int offset) {
        if (offset & 1 || offset >= 0x40) return offset == 0x40 || offset == 0x42 ? 0x00 : 0xFF;
        static constexpr uint8_t ROM[16] = {0xC1, 3, 0, 0, 514 >> 8, 514 & 0xFF};
        const uint8_t value = ROM[offset >> 2], half = (uint8_t)(offset & 2 ? value << 4 : value & 0xF0);
        return (uint8_t)((offset < 4 ? half : ~half) | 0x0F);
    }

    uint8_t byte(uint32_t address, int64_t now, bool strobe) {
        if (address < AUTOCONFIG) return address >> 16 == BOOKMARKS >> 16 ? s.bookmarks[address & (s.bookmarks.size() - 1)] : 0xFF;   // no card
        if (!mine(address)) return address >> 16 == AUTOCONFIG >> 16 && !s.base && !s.hidden ? autoconfig((int)(address & 0xFFFF)) : 0xFF;
        const int offset = (int)(address & 0xFF);
        if (offset >= 0xB0 && offset < 0xC0 && offset & 1) {
            const uint8_t value = strobe ? s.tpi.read((offset - 0xB1) >> 1) : s.tpi.peek((offset - 0xB1) >> 1);
            return value;
        }
        switch (offset) {
            case 0x40: return 0;
            case 0x41: return (uint8_t)(1 | (s.done ? 0xA0 : 0) | (s.done && (s.control & INTEN) ? 0x10 : 0));     // 1: the FIFO is empty
            case 0x42: return 0;
            case 0x43: return s.control;
            case 0x80: case 0x81: case 0x82: case 0x83: return (uint8_t)(s.words >> 8 * (0x83 - offset));
            case 0x84: case 0x85: case 0x86: case 0x87: return (uint8_t)(s.address >> 8 * (0x87 - offset));
            case 0xA1: {
                if (!strobe) return 0xFF;
                const uint8_t value = s.drive.read(now);
                wire(now);
                return value;
            }
            default: return 0xFF;                       // the place of the SCSI chip (+$91, +$93) is empty, and the ROM's driver sees it so
        }
    }

    void put(uint32_t address, uint8_t value, int64_t now) {
        if (address < AUTOCONFIG) {
            if (address >> 16 == BOOKMARKS >> 16) s.bookmarks[address & (s.bookmarks.size() - 1)] = value;
            return;
        }
        if (!mine(address)) {
            if (address >> 16 != AUTOCONFIG >> 16 || s.base || s.hidden) return;
            switch (address & 0xFFFF) {
                case 0x4A: s.low = value >> 4; break;
                case 0x48: s.base = (uint32_t)((value & 0xF0) | s.low); break;
                case 0x4C: s.hidden = true; break;
            }
            return;
        }
        const int offset = (int)(address & 0xFF);
        if (offset >= 0xB0 && offset < 0xC0 && offset & 1) {
            const uint8_t before = s.tpi.port_b();
            s.tpi.write((offset - 0xB1) >> 1, value);
            const uint8_t after = s.tpi.port_b(), risen = after & ~before;
            s.drive.select(!(after & 2), !(after & 1));
            if (risen & 0x40) s.shift = (uint16_t)(s.shift >> 1 | (after & 0x20 ? 0x8000 : 0));
            if (risen & 0x80) s.drive.volume((s.shift >> 4 & 0x3FF) * CdSound::FULL / 0x3FF);
            return;
        }
        if (offset >= 0x80 && offset < 0x88) {
            uint32_t &reg = offset < 0x84 ? s.words : s.address;
            const int shift = 8 * (3 - (offset & 3));
            reg = (reg & ~(0xFFu << shift)) | (uint32_t)value << shift;
        } else if (offset == 0x43) {
            if (value & ~s.control & PREST) { s.running = s.done = false; s.drive.reset(now); }
            s.control = value;
        } else if (offset == 0xA1) {
            s.drive.write(value, now);
            wire(now);
        }
    }

    void act(int offset, int64_t) {
        if (offset == 0xE0) s.running = true;
        else if (offset == 0xE2) s.running = false;
        else if (offset == 0xE4) s.done = false;
    }

    void transfer(int64_t now) {
        if (!s.running) return;
        // While the console speaks to the drive, the port carries commands and answers: the copy waits.
        for (int count = WORDS_PER_LINE; count && s.words && s.drive.giving(); count--) {
            for (uint32_t half = 0; half < 2; half++) ram.write(ram.self, (s.address + half) & 0xFFFFFF, s.drive.read(now));
            s.address += 2;
            s.words--;
        }
        if (!s.words && (s.control & TCEN)) { s.running = false; s.done = true; }
    }

    // The drive's lines, as port C sees them: high when nothing is asked.
    void wire(int64_t) {
        s.tpi.line(2, !s.drive.status_changed());
        s.tpi.line(3, !s.drive.answer_ready());
    }

    Memory ram;
    struct State {
        State(int64_t clock_hz, int64_t line_clocks) : drive(clock_hz, line_clocks) {}
        Cr511 drive;
        Tpi6525 tpi;
        std::array<uint8_t, 2048> bookmarks{};
        uint32_t words = 0, address = 0, base = 0;      // base: the board's 64 KiB bank, 0 until it is given one
        uint16_t shift = 0;
        uint8_t control = 0, low = 0;
        bool running = false, done = false, hidden = false;
    } s;
};

}

namespace rr_cd32 {

const Model model = {"Commodore CDTV", false, 0x40000, 0xF00000, 2048, {{0xDC8000, 0xDD0000}, {0xE00000, 0xF00000}},
                     [](int64_t clock_hz, int64_t line_clocks, Memory memory) -> std::unique_ptr<Board> { return std::make_unique<rr_cdtv::CdtvBoard>(clock_hz, line_clocks, memory); }};

}
