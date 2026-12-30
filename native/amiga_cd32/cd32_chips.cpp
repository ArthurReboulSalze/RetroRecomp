// The Amiga CD32 and the CDTV on our own chips, RR-Chips (native/amiga_chips), behind the same cd32_machine.h as cd32_machine.cpp, which is the one on
// vAmiga's. A program links one of the two. The board, the disc, the sound of the CD and the view are the same files for both. Original Retro-Recomp code, MIT.
#include "game_cpu.h"

#include "cd32_frame.h"
#include "cd32_sound.h"

#include <cstdlib>

namespace vamiga::moira { extern u32 rr_moira_trap_base, rr_moira_trap_size, rr_moira_slave_base, rr_moira_slave_size; }

namespace rr_cd32 {
namespace {

// The machine's picture has two frames in turn, of so many lines each; its rows begin where the beam's line does, or after its blanking
// (rr_machine_picture_width) when a line of it is wider than a PAL one's 227 colour clocks.
constexpr int LINES = 313, BLANKED_CLOCKS = 0x12, PAL_CLOCKS = 227;
constexpr int64_t CRYSTAL_PER_CLOCK = 8;
constexpr uint32_t SAMPLES = 2048, POWER_TICK = 4, NTSC = 2, INTERLACED = 4, LONG_FRAME = 8;
// No pixel of the machine's: what a row is marked with until the beam draws on it.
constexpr uint16_t UNDRAWN = 0xFFFF;
constexpr uint32_t UNDRAWN_WIDE = 0xFFFFFFFF;
// Two of Paula's channels at their loudest, as RR-Chips gives them (src/sound.cpp): the disc keeps the distance from them it has beside vAmiga's.
constexpr float CHIPS_FULL = 2 * 128 * 64 * 0.708f / 32767;

// The 4,096 colours as RR shows them: a step is 16 of 256, and a half-brite pixel (bit 15) has half of that.
uint32_t argb(uint32_t colour) {
    const uint32_t full = (colour & 0xF00) << 12 | (colour & 0x0F0) << 8 | (colour & 0x00F) << 4;
    return 0xFF000000u | (full - (full >> 1 & (0u - (colour >> 15))));
}
// For comparisons with the machine on vAmiga's chips, as in native/amiga_chips/session.
bool like_vamiga() {
    static const bool on = std::getenv("RR_LIKE_VAMIGA") != nullptr;
    return on;
}

struct StateHead {
    uint32_t magic, chips, rows, before, before_long, mounted, pad, second, second_in, buttons;
    uint8_t keys[128];
    uint64_t frames;
    RrGameCpu::State cpu;
};
constexpr uint32_t STATE_MAGIC = 0x43334443;                    // "CD3C"

}

struct Machine::Parts {
    explicit Parts(bool ntsc) : view(PICTURE_WIDTH, ntsc ? PICTURE_LINES_NTSC : PICTURE_LINES_PAL, ntsc), cpu(model.cd32), ntsc(ntsc) {}
    View view;
    RrGameCpu cpu;
    bool ntsc;
    std::vector<uint64_t> bytes, image;                         // the chips, aligned; and the room to look at those of a state before they are taken
    RrMachine *machine = nullptr;
    RrMemory memory{};
    RrBoard door{};
    std::vector<uint8_t> chip, kickstart, extended;
    std::vector<uint16_t> raster;
    std::vector<uint32_t> wide;                                 // an AGA machine's, in place of `raster`
    size_t line = 0;                                            // pixels of a row of it
    std::unique_ptr<Board> board;
    std::unique_ptr<Code> code;
    unsigned pad = 0, second = 0, buttons = 0;
    bool second_in = false;                                     // port 1 has the second player's pad and no longer a mouse
    int port1 = 0;                                              // the player's choice for it (Machine::port1)
    uint8_t keys[128] = {};
    Disc *disc = nullptr;
    std::vector<uint8_t> beginning;                             // the machine as it was switched on (restart)
    uint64_t frames = 0;
    Fields shown;
    std::vector<int16_t> samples, sound;
    std::vector<float> mix;

    int64_t now() const { return cpu.clocks * CRYSTAL_PER_CLOCK; }
    int first_line() const { return ntsc ? FIRST_LINE_NTSC : FIRST_LINE_PAL; }
    int height() const { return ntsc ? PICTURE_LINES_NTSC : PICTURE_LINES_PAL; }
    int each() const { return model.cd32 ? 2 : 1; }             // of the machine's pixels in one of the picture's
    bool blanked() const { return line != (size_t)(PAL_CLOCKS * 4 * each()); }
    size_t first_pixel() const { return (size_t)((FIRST_TEXEL / 2 + (blanked() ? 0 : 4 * BLANKED_CLOCKS)) * each()); }
    size_t row_bytes() const { return line * (model.cd32 ? 4 : 2); }
    uint8_t *row(size_t n) { return (model.cd32 ? (uint8_t *)wide.data() : (uint8_t *)raster.data()) + n * row_bytes(); }
    bool is_undrawn(size_t n) const { return model.cd32 ? wide[n * line + first_pixel()] == UNDRAWN_WIDE : raster[n * line + first_pixel()] == UNDRAWN; }
    void mark_undrawn(size_t n) {
        if (model.cd32) wide[n * line + first_pixel()] = UNDRAWN_WIDE;
        else raster[n * line + first_pixel()] = UNDRAWN;
    }
    size_t rows_room() const { return (size_t)height() + 8; }

    void plug_board();
    void switch_on();
    void set_ports();
    void read_picture();
    template <class Pixel, class Convert> void read_rows(std::vector<Pixel> &from, Pixel undrawn, Convert convert);
    template <class Each> void drawn_rows(Each each_row);
    static Parts &of(void *self) { return *static_cast<Parts *>(self); }
};

// The board beside our chips: what amiga_cd32_vamiga.py gives vAmiga's Core.
void Machine::Parts::plug_board() {
    Memory ram;                                                 // the controller of the drive reaches the chip RAM only
    ram.self = this;
    ram.read = [](void *self, uint32_t a) -> uint8_t { Parts &p = of(self); return a < p.chip.size() ? p.chip[a] : 0xFF; };
    ram.write = [](void *self, uint32_t a, uint8_t v) { Parts &p = of(self); if (a < p.chip.size()) p.chip[a] = v; };
    board = model.board(ntsc ? CRYSTAL_NTSC : CRYSTAL_PAL, LINE_CLOCKS, ram);
    door.self = this;
    door.rom = extended.data(), door.rom_at = model.extended, door.rom_size = (uint32_t)extended.size();
    for (const auto &[first, end] : model.claims) for (uint32_t bank = first >> 15; bank < end >> 15; bank++) door.banks[bank] = 1;
    door.wide = door.overlay_ends = model.cd32;
    door.no_drive = 1;
    door.read = [](void *self, uint32_t a, uint32_t size, uint64_t now) { return of(self).board->read(a, (int)size, (int64_t)now * CRYSTAL_PER_CLOCK, true); };
    door.write = [](void *self, uint32_t a, uint32_t size, uint32_t value, uint64_t now) { of(self).board->write(a, (int)size, value, (int64_t)now * CRYSTAL_PER_CLOCK); };
    door.line = [](void *self, uint64_t now, int32_t heard) { of(self).board->line((int64_t)now * CRYSTAL_PER_CLOCK, heard != 0); };
    door.interrupt = [](void *self) -> int32_t { return of(self).board->irq(); };
    door.reset = [](void *self, uint64_t now) { of(self).board->reset((int64_t)now * CRYSTAL_PER_CLOCK); };
}

void Machine::Parts::switch_on() {
    rr_machine_by_clock(machine, std::getenv("RR_CLOCK_BY_CLOCK") != nullptr);
    set_ports();
    vamiga::moira::rr_moira_trap_base = vamiga::moira::rr_moira_trap_size = 0;
    vamiga::moira::rr_moira_slave_base = vamiga::moira::rr_moira_slave_size = 0;
    cpu.switch_on();
    // The beam starts at the top of a frame, where the one before it ends: that one is none of the game's. The CD32 counts it, for its frames to
    // have the numbers they have on vAmiga's chips.
    if (model.cd32) return;
    cpu.run(), cpu.pending = 0;
    rr_machine_take_samples(machine), rr_machine_next_frame(machine);
}

Machine::Machine(const std::vector<uint8_t> &kickstart, const std::vector<uint8_t> &extended, bool ntsc) : parts(new Parts(ntsc)) {
    if (kickstart.size() != model.rom_bytes || extended.size() != model.rom_bytes)
        throw std::invalid_argument(std::string(model.name) + ": its Kickstart and its extended ROM are needed, " + std::to_string(model.rom_bytes / 1024) + " KiB each.");
    Parts &p = *parts;
    p.kickstart = kickstart, p.extended = extended;
    p.chip.assign(model.cd32 ? 0x200000 : 0x100000, 0);         // the CDTV has the Agnus of 1 MiB, and all its memory is chip RAM
    p.bytes.assign(rr_machine_size() / 8 + 2, 0);
    p.image = p.bytes;
    p.machine = (RrMachine *)(((uintptr_t)p.bytes.data() + 15) & ~(uintptr_t)15);
    (model.cd32 ? rr_machine_init_1200 : rr_machine_init)(p.machine, 0, 0, POWER_TICK, RR_AMIGA_AUDIO_RATE);
    rr_machine_model(p.machine, ntsc ? NTSC : 0);
    p.line = rr_machine_picture_width(p.machine);
    if (model.cd32) p.wide.assign(p.line * LINES * 2, UNDRAWN_WIDE);
    else p.raster.assign(p.line * LINES * 2, UNDRAWN);
    p.samples.assign(2 * SAMPLES, 0);
    p.plug_board();
    p.memory.chip = p.chip.data(), p.memory.chip_size = (uint32_t)p.chip.size();
    p.memory.rom = p.kickstart.data(), p.memory.rom_size = (uint32_t)p.kickstart.size();
    p.memory.picture = model.cd32 ? nullptr : p.raster.data(), p.memory.wide = model.cd32 ? p.wide.data() : nullptr, p.memory.pictures = 2;
    p.memory.samples = (int16_t(*)[2])p.samples.data(), p.memory.sample_room = SAMPLES;
    p.memory.board = &p.door;
    p.cpu.machine = p.machine, p.cpu.memory = &p.memory;
    p.code = std::make_unique<Code>(p.cpu);
    p.shown.start(p.height());
    p.switch_on();
    p.beginning.resize(state_bound());
    p.beginning.resize(save(p.beginning.data(), p.beginning.size()));
}

Machine::~Machine() = default;

void Machine::insert(Disc *disc) {
    parts->disc = disc;
    parts->board->insert(disc, parts->now());
}

// The rows of the last whole frame, each as the picture has it. One the beam did not draw on since it was last read is black.
template <class Pixel, class Convert> void Machine::Parts::read_rows(std::vector<Pixel> &from, Pixel undrawn, Convert convert) {
    const size_t start = (rr_machine_state(machine) >> 4 & 1) * line * LINES + first_pixel();
    // The end of a row of the picture, where the machine's has ended: the start of its next one.
    const size_t beyond = (size_t)std::max<int64_t>(0, (int64_t)first_pixel() + PICTURE_WIDTH * each() - (int64_t)line);
    for (int y = 0; y < height(); y++) {
        Pixel *in = &from[start + (size_t)(first_line() + y) * line];
        uint32_t *out = shown.field.data() + (size_t)y * PICTURE_WIDTH;
        if (in[0] == undrawn) std::fill_n(out, PICTURE_WIDTH, 0xFF000000u);
        else for (int x = 0; x < PICTURE_WIDTH; x++) out[x] = convert(in[x * each()]);
        in[0] = undrawn;
        // And the last row that was drawn has no next one to end with.
        const size_t missing = (beyond + (size_t)each() - 1) / (size_t)each();
        if (missing && in[line] == undrawn) std::fill_n(out + PICTURE_WIDTH - missing, missing, out[PICTURE_WIDTH - missing - 1]);
    }
}

void Machine::Parts::read_picture() {
    shown.field.resize((size_t)PICTURE_WIDTH * (size_t)height());
    if (model.cd32) read_rows(wide, UNDRAWN_WIDE, [](uint32_t pixel) { return 0xFF000000u | pixel; });
    else read_rows(raster, UNDRAWN, [](uint16_t pixel) { return argb(pixel); });
    const uint32_t flags = rr_agnus_flags(rr_machine_agnus(machine));
    shown.show(height(), flags & INTERLACED, flags & LONG_FRAME);
}

void Machine::frame() {
    Parts &p = *parts;
    while (!(p.cpu.pending & RrGameCpu::FRAME_OVER)) p.cpu.run();
    p.cpu.pending &= ~(uint32_t)RrGameCpu::FRAME_OVER;
    rr_machine_next_frame(p.machine);
    p.frames++;
    uint16_t window[4];
    rr_machine_take_window(p.machine, window);
    if (window[3]) {
        const auto column = [](int edge) { return (edge - BLANKED_CLOCKS * 8 - FIRST_TEXEL) / 2; };
        p.view.window(column(window[0]), window[1] - p.first_line(), column(window[2] + 1), window[3] - p.first_line());
    }
    p.view.frame();
    const size_t count = rr_machine_take_samples(p.machine);
    p.mix.resize(count * 2);
    for (size_t i = 0; i < count * 2; i++) p.mix[i] = (float)p.samples[i] / 32767.0f;
    p.board->sound().render(p.mix.data(), count, CHIPS_FULL);
    to_samples(p.mix, count, p.sound);
    p.read_picture();
}

// What the ports' lines show: the first player in port 2, the mouse or the second player in port 1. A CDTV has joysticks, a CD32 its own pads.
void Machine::Parts::set_ports() {
    rr_machine_like_vamiga(machine, like_vamiga(), like_vamiga() && !second_in);
    if (model.cd32) rr_lisa_habits(rr_machine_lisa(machine), like_vamiga() ? 0xFF : 0);
    const auto stick = [](unsigned bits) {
        // Opposite directions at once, which no stick gives, are none.
        for (unsigned both : {3u, 12u}) if ((bits & both) == both) bits &= ~both;
        return (uint8_t)(bits & 15);
    };
    rr_port_stick(rr_machine_port(machine, 1), stick(pad));
    if (second_in) rr_port_stick(rr_machine_port(machine, 0), stick(second));
    const bool fire1 = second_in ? second & RR_AMIGA_JOY_FIRE : buttons & 1, second1 = second_in ? second & RR_AMIGA_JOY_FIRE2 : buttons & 2;
    const bool fire2 = pad & RR_AMIGA_JOY_FIRE, second2 = pad & RR_AMIGA_JOY_FIRE2;
    rr_cia_outside(rr_machine_cia(machine, 0), (uint8_t)(0xFF ^ fire1 << 6 ^ fire2 << 7), 0xFF);
    rr_paula_buttons(rr_machine_paula(machine), (uint16_t)(second1 << 10 | second2 << 14));
    if (!model.cd32) return;
    // The pad's order of the buttons: blue (Fire 2), red (Fire), then the session's five in theirs.
    const auto held = [](unsigned bits) { return (uint8_t)(!!(bits & RR_AMIGA_JOY_FIRE2) | !!(bits & RR_AMIGA_JOY_FIRE) << 1 | (bits & RR_AMIGA_JOY_CD32) / RR_AMIGA_JOY_YELLOW << 2); };
    rr_machine_pad(machine, 0, second_in, held(second)), rr_machine_pad(machine, 1, 1, held(pad));
}

void Machine::mouse(int dx, int dy, unsigned buttons) {
    Parts &p = *parts;
    if (p.port1 == 2) dx = dy = 0, buttons = 0;
    if (!dx && !dy && buttons == p.buttons) return;
    p.second_in = false;
    p.buttons = buttons;
    if (dx || dy) rr_port_mouse(rr_machine_port(p.machine, 0), (int8_t)std::clamp(dx, -127, 127), (int8_t)std::clamp(dy, -127, 127));
    p.set_ports();
}

void Machine::port1(int mode) { parts->port1 = mode == 1 || mode == 2 ? mode : 0; }
int Machine::port1_device() const { return parts->second_in; }

void Machine::key(unsigned code, bool down) {
    if (code > 127 || (parts->keys[code] != 0) == down) return;
    parts->keys[code] = down;
    rr_keyboard_key(rr_machine_keyboard(parts->machine), (uint8_t)code, down);
}

void Machine::pad(unsigned bits, unsigned second) {
    Parts &p = *parts;
    if (p.port1 == 1) second = 0;
    const bool in = p.port1 ? p.port1 == 2 : second || p.second_in;
    if (bits == p.pad && second == p.second && in == p.second_in) return;
    p.pad = bits, p.second = second, p.second_in = in;
    p.set_ports();
}

uint64_t Machine::frames() const { return parts->frames; }
const std::vector<uint32_t> &Machine::picture() const { return parts->shown.picture; }
int Machine::picture_lines() const { return parts->shown.lines; }
const std::vector<int16_t> &Machine::sound() const { return parts->sound; }
const Rect &Machine::shown() const { return parts->view.shown(); }
uint32_t Machine::pc() const { return parts->cpu.getPC() & 0xFFFFFF; }
Board &Machine::board() { return *parts->board; }
Code &Machine::code() { return *parts->code; }
void Machine::write_memory(const std::string &path) const { write_chip_ram(path, parts->chip.data(), (uint32_t)parts->chip.size()); }

Machine::Hashes Machine::hashes() const {
    const Parts &p = *parts;
    uint32_t registers[18];
    for (int i = 0; i < 8; i++) { registers[i] = p.cpu.getD(i); registers[8 + i] = p.cpu.getA(i); }
    registers[16] = p.cpu.getPC0();
    registers[17] = p.cpu.getSR();
    return frame_hashes(registers, p.now(), p.board->saves(), p.chip.data(), p.chip.size(), p.shown.picture, p.sound);
}

// ---- the whole machine as bytes: the chips are one block, the memory another; then the processor, the board, the rows of the next picture the beam has
// drawn already, and the last field of an interlaced screen.

// The rows of the two pictures that were drawn on since they were read, and those around the beam, which may have come no further than their start.
template <class Each> void Machine::Parts::drawn_rows(Each each_row) {
    const int beam = (int)(rr_agnus_beam(rr_machine_agnus(machine)) >> 16);
    size_t kept = 0;
    for (int picture = 0; picture < 2; picture++)
        for (int y = first_line(); y <= first_line() + height() && y < LINES; y++)
            if (const size_t n = (size_t)(picture * LINES + y); (std::abs(y - beam) <= 1 || !is_undrawn(n)) && kept < rows_room()) kept++, each_row((uint32_t)n);
}

size_t Machine::state_bound() const {
    const Parts &p = *parts;
    return sizeof(StateHead) + rr_machine_size() + p.chip.size() + p.board->state_size() + p.rows_room() * (4 + p.row_bytes()) +
           (size_t)p.height() * PICTURE_WIDTH * sizeof(uint32_t);
}

size_t Machine::save(uint8_t *out, size_t capacity) const {
    Parts &p = *parts;
    if (!out || capacity < state_bound()) return 0;
    StateHead head;
    std::memset((void *)&head, 0, sizeof head);
    size_t at = sizeof head;
    auto put = [&](const void *data, size_t size) { if (size) std::memcpy(out + at, data, size); at += size; };
    put(p.machine, rr_machine_size());
    put(p.chip.data(), p.chip.size());
    p.board->save(out + at);
    at += p.board->state_size();
    p.drawn_rows([&](uint32_t n) { put(&n, sizeof n), put(p.row(n), p.row_bytes()), head.rows++; });
    head.before = p.shown.before.empty() ? 0 : 1;
    put(p.shown.before.data(), p.shown.before.size() * sizeof(uint32_t));
    head.magic = STATE_MAGIC;
    head.chips = (uint32_t)rr_machine_size();
    head.before_long = p.shown.before_long;
    head.mounted = p.board->mounted();
    head.pad = p.pad, head.second = p.second, head.second_in = p.second_in, head.buttons = p.buttons;
    std::memcpy(head.keys, p.keys, sizeof head.keys);
    head.frames = p.frames;
    p.cpu.save(head.cpu);
    std::memcpy(out, &head, sizeof head);
    return at;
}

bool Machine::load(const uint8_t *in, size_t size) {
    Parts &p = *parts;
    StateHead head;
    if (!in || size < sizeof head) return false;
    std::memcpy((void *)&head, in, sizeof head);
    const size_t field = (size_t)p.height() * PICTURE_WIDTH, chips = rr_machine_size();
    // Looked at whole before any of it is taken: a refused one changes nothing.
    if (head.magic != STATE_MAGIC || head.chips != chips || head.rows > p.rows_room() || head.before > 1 || head.second_in > 1 || !p.cpu.fits(head.cpu) ||
        size != sizeof head + chips + p.chip.size() + p.board->state_size() + head.rows * (4 + p.row_bytes()) + head.before * field * sizeof(uint32_t))
        return false;
    RrMachine *const looked_at = (RrMachine *)(((uintptr_t)p.image.data() + 15) & ~(uintptr_t)15);
    std::memcpy((void *)looked_at, in + sizeof head, chips);
    // The machine's own beginning is not between two frames, where the chips' check wants a state: the processor has read its first words.
    if (in != p.beginning.data() && !rr_machine_fits(looked_at, p.machine, &p.memory)) return false;
    const uint8_t *from = in + sizeof head + chips;
    const uint8_t *const rows = from + p.chip.size() + p.board->state_size();
    for (uint32_t n = 0, row; n < head.rows; n++) {
        std::memcpy(&row, rows + n * (4 + p.row_bytes()), 4);
        if (row >= 2 * LINES) return false;
    }
    auto take = [&](void *data, size_t bytes) { if (bytes) std::memcpy(data, from, bytes); from += bytes; };
    std::memcpy((void *)p.machine, looked_at, chips);
    take(p.chip.data(), p.chip.size());
    p.board->load(from, head.mounted != 0, p.disc);
    from += p.board->state_size();
    for (size_t n = 0; n < 2 * LINES; n++) p.mark_undrawn(n);
    for (uint32_t n = 0, row; n < head.rows; n++) take(&row, sizeof row), take(p.row(row), p.row_bytes());
    p.shown.before.resize(head.before ? field : 0);
    take(p.shown.before.data(), p.shown.before.size() * sizeof(uint32_t));
    p.shown.before_long = head.before_long != 0;
    p.frames = head.frames;
    p.pad = head.pad, p.second = head.second, p.second_in = head.second_in != 0, p.buttons = head.buttons;
    for (int n = 0; n < 128; n++) p.keys[n] = head.keys[n] != 0;
    p.cpu.load(head.cpu);
    return true;
}

void Machine::restart() {
    Parts &p = *parts;
    const auto saves = p.board->saves();
    if (!load(p.beginning.data(), p.beginning.size())) throw std::runtime_error(std::string(model.name) + " could not be started again.");
    p.board->load_saves(saves.data());
    insert(p.disc);
}

}
