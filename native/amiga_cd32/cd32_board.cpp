// The Amiga CD32 as a model of the CD machines (cd_board.h): Akiko is the whole of its board. Original Retro-Recomp code, MIT.
#include "akiko.h"

namespace rr_cd32 {

namespace {
class Cd32Board final : public Board {
public:
    Cd32Board(int64_t clock_hz, int64_t line_clocks, Memory memory) : akiko(clock_hz, line_clocks, memory) {}
    uint32_t read(uint32_t address, int size, int64_t now, bool strobe) override { return akiko.read(address, size, now, strobe); }
    void write(uint32_t address, int size, uint32_t value, int64_t now) override { akiko.write(address, size, value, now); }
    void line(int64_t now, bool heard) override { akiko.drive.hear(heard); akiko.advance(now); }
    bool irq() const override { return akiko.irq(); }
    void reset(int64_t now) override { akiko.reset(false, now); }
    void insert(Disc *disc, int64_t now) override { akiko.drive.mount(disc, now); }
    bool mounted() const override { return akiko.drive.mounted() != nullptr; }
    CdSound &sound() override { return akiko.drive.sound; }
    bool playing() const override { return akiko.drive.heard_now(); }
    std::vector<uint8_t> saves() const override { const auto image = akiko.eeprom.image(); return {image.begin(), image.end()}; }
    void load_saves(const uint8_t *bytes) override { akiko.eeprom.load(bytes); }
    size_t state_size() const override { return Akiko::state_size(); }
    void save(uint8_t *out) const override { akiko.save(out); }
    void load(const uint8_t *in, bool mounted, Disc *disc) override { akiko.load(in, mounted, disc); }
    void trace(void *self, Trace each) override { akiko.drive.trace_self = self; akiko.drive.trace = each; }

private:
    Akiko akiko;
};
}

const Model model = {"Amiga CD32", true, 0x80000, 0xE00000, Eeprom::CAPACITY, {{0xB80000, 0xB90000}},
                     [](int64_t clock_hz, int64_t line_clocks, Memory memory) -> std::unique_ptr<Board> { return std::make_unique<Cd32Board>(clock_hz, line_clocks, memory); }};

}
