// The Amiga CD32 (see cd32_machine.h). Original Retro-Recomp code, MIT; links vAmiga Core (MPL-2.0).
#include "vaconfig.h"
#include "Emulator.h"
#include "Amiga.h"

#include "cd32_machine.h"

#include <algorithm>
#include <stdexcept>

using namespace vamiga;

namespace vamiga { extern bool rr_overlay_over; }       // amiga_vamiga.py, Memory.cpp

namespace rr_cd32 {

// The Core counts its time in clocks of the 28 MHz crystal, 8 per colour clock, 227 colour clocks per line.
static constexpr int64_t CRYSTAL_PAL = 28375160, CRYSTAL_NTSC = 28636360, LINE_CLOCKS = 227 * 8;
// The first line and texel of the picture in the Core's texture, a super-hires texel each. The console's screen starts at line 29, texel 244.
static constexpr int FIRST_LINE_PAL = 28, FIRST_LINE_NTSC = 26, FIRST_TEXEL = 240;

// What two of Paula's channels at their loudest give on one side in the Core (AudioPort: 128 * 64 * 0.000025 each). A disc at full scale is
// given the same: the level between the two on a real console has not been measured.
static constexpr float PAULA_FULL = 0.4096f;

struct Machine::Parts {
    // Never deleted: vAmiga's destructor stops a thread, and this machine has none (the host runs it frame by frame).
    Emulator *emulator = new Emulator;
    Amiga *amiga = nullptr;
    std::unique_ptr<Akiko> akiko;
    std::unique_ptr<Code> code;
    bool ntsc = false, held = false;
    unsigned pad = 0;
    uint64_t frames = 0;
    std::vector<uint32_t> picture, field, before;       // what is shown; this frame's lines, and the last frame's while interlaced
    int lines = 0;                                      // of `picture`
    bool before_long = false;
    std::vector<int16_t> sound;
    std::vector<float> mix;

    int64_t now() const { return amiga->agnus.clock; }
    // The interrupt line of Akiko: Paula sees it go down here, and holds the request while it stays down (Paula::setINTREQ).
    void interrupt() {
        const bool down = akiko->irq();
        if (down && !held) amiga->paula.raiseIrq(IrqSource::PORTS);
        held = down;
    }
    // The Core's frames begin as a checkerboard, and keep the last picture where a frame draws no line: a frame of fewer lines than the
    // display (a game's own height) must end in black.
    void blacken(const Texture &texture) const {
        uint32_t *pixels = (uint32_t *)texture.pixels.ptr;
        std::fill_n(pixels + (size_t)(ntsc ? FIRST_LINE_NTSC : FIRST_LINE_PAL) * Tex::width,
                    (size_t)(ntsc ? PICTURE_LINES_NTSC : PICTURE_LINES_PAL) * Tex::width, 0xFF000000u);
    }
    static Parts &of(void *self) { return *static_cast<Parts *>(self); }
};

Machine::Machine(const std::vector<uint8_t> &kickstart, const std::vector<uint8_t> &extended, bool ntsc) : parts(new Parts) {
    if (kickstart.size() != ROM_BYTES || extended.size() != ROM_BYTES) throw std::invalid_argument("The Amiga CD32 needs its Kickstart and its extended ROM, 512 KiB each.");
    if (vamiga::rr_akiko_bus.self) throw std::logic_error("One Amiga CD32 per process.");
    Parts &p = *parts;
    Emulator &e = *p.emulator;
    p.ntsc = ntsc;
    e.initialize();
    e.set(ConfigScheme::A1200_2MB);                     // the same processor, chips, bus and memory
    e.set(Opt::AMIGA_VIDEO_FORMAT, ntsc ? (i64)TV::NTSC : (i64)TV::PAL);
    e.set(Opt::RTC_MODEL, (i64)RTCRevision::NONE);
    e.set(Opt::DRIVE_CONNECT, 0, {0});
    e.set(Opt::DENISE_CLX_SPR_SPR, 1);
    e.set(Opt::DENISE_CLX_SPR_PLF, 1);
    e.set(Opt::DENISE_CLX_PLF_PLF, 1);
    e.set(Opt::LA_CONNECT, 0);
    e.set(Opt::MON_PALETTE, (i64)Palette::RGB);
    e.set(Opt::MEM_RAM_INIT_PATTERN, (i64)RamInitPattern::ALL_ZEROES);
    e.set(Opt::AUD_ASR, 0);
    e.set(Opt::AUD_FILTER_TYPE, (i64)FilterType::A1200);  // no fixed low-pass on this board: only the one the power light switches
    e.set(Opt::HOST_TEX_FORMAT, (i64)TexFormat::ARGB);
    e.set(Opt::MEM_EXT_START, 0xE0);
    p.amiga = &e.rrMain();
    p.code = std::make_unique<Code>(*p.amiga);

    rr_cd32::Memory ram;                                // the controller of the drive reaches the chip RAM only
    ram.self = &p;
    ram.read = [](void *self, uint32_t a) -> uint8_t { Amiga &m = *Parts::of(self).amiga; return a < 0x200000 ? m.mem.chip[a] : 0xFF; };
    ram.write = [](void *self, uint32_t a, uint8_t v) { Amiga &m = *Parts::of(self).amiga; if (a < 0x200000) m.mem.patch(a, (u8)v); };
    p.akiko = std::make_unique<Akiko>(ntsc ? CRYSTAL_NTSC : CRYSTAL_PAL, LINE_CLOCKS, ram);

    RrAkikoBus &bus = vamiga::rr_akiko_bus;
    bus.self = &p;
    bus.read = [](void *self, u32 a, int size, bool strobe) -> u32 {
        Parts &q = Parts::of(self);
        const u32 value = q.akiko->read(a, size, q.now(), strobe);
        if (strobe) q.interrupt();
        return value;
    };
    bus.write = [](void *self, u32 a, int size, u32 value) {
        Parts &q = Parts::of(self);
        q.akiko->write(a, size, value, q.now());
        q.interrupt();
    };
    bus.line = [](void *self) { Parts &q = Parts::of(self); q.akiko->drive.hear(vamiga::rr_akiko_bus.heard); q.akiko->advance(q.now()); q.interrupt(); };
    bus.irq = [](void *self) { return Parts::of(self).akiko->irq(); };
    bus.reset = [](void *self) { Parts &q = Parts::of(self); q.akiko->reset(false, q.now()); q.held = false; rr_overlay_over = false; };

    rr_overlay_over = false;                            // the ROM is at 0 until the Kickstart hides it (amiga_cd32_vamiga.py)
    p.amiga->audioPort.setSampleRate((double)RR_AMIGA_AUDIO_RATE);
    p.amiga->mem.loadRom(kickstart.data(), (isize)kickstart.size());
    p.amiga->mem.loadExt(extended.data(), (isize)extended.size());
    p.amiga->powerOn();
    p.amiga->run();
    p.amiga->controlPort1.setDevice(ControlPortDevice::MOUSE);
    p.amiga->controlPort2.setDevice(ControlPortDevice::JOYSTICK);
    p.amiga->controlPort1.joystick.rrCd32 = p.amiga->controlPort2.joystick.rrCd32 = true;
    for (isize i = 0; i < RUN_BEHIND_FRAMES + 2; i++) p.blacken(p.amiga->denise.pixelEngine.getStableBuffer(-i));
    p.lines = ntsc ? PICTURE_LINES_NTSC : PICTURE_LINES_PAL;
    p.picture.assign((size_t)PICTURE_WIDTH * (size_t)p.lines, 0xFF000000u);
}

Machine::~Machine() { vamiga::rr_akiko_bus = RrAkikoBus{}; }

void Machine::insert(Disc *disc) { parts->akiko->drive.mount(disc, parts->now()); }

void Machine::frame() {
    Parts &p = *parts;
    Amiga &amiga = *p.amiga;
    amiga.computeFrame();
    p.frames++;
    Message m;
    std::exception_ptr e;
    while (amiga.msgQueue.get(m, e)) {}

    const size_t count = (size_t)amiga.audioPort.stream.count();
    p.mix.resize(count * 2);
    const size_t got = count ? (size_t)amiga.audioPort.copyInterleaved(p.mix.data(), (isize)count) : 0;
    p.akiko->drive.sound.render(p.mix.data(), got, PAULA_FULL);
    p.sound.resize(got * 2);
    for (size_t i = 0; i < got * 2; i++) p.sound[i] = (int16_t)std::clamp(p.mix[i] * 32767.0f, -32768.0f, 32767.0f);

    const Texture &texture = amiga.denise.pixelEngine.getStableBuffer();
    const uint32_t *pixels = (const uint32_t *)texture.pixels.ptr;
    const int first = p.ntsc ? FIRST_LINE_NTSC : FIRST_LINE_PAL;
    const int height = p.ntsc ? PICTURE_LINES_NTSC : PICTURE_LINES_PAL;
    p.field.resize((size_t)PICTURE_WIDTH * (size_t)height);
    for (int y = 0; y < height; y++) {
        const uint32_t *row = pixels + (size_t)(first + y) * Tex::width + FIRST_TEXEL;
        uint32_t *out = p.field.data() + (size_t)y * PICTURE_WIDTH;
        for (int x = 0; x < PICTURE_WIDTH; x++) out[x] = 0xFF000000u | row[2 * x];
    }
    p.blacken(texture);                                 // shown: the Core draws the next frames over it
    if (!amiga.denise.lace()) {
        p.lines = height;
        p.picture = p.field;
        p.before.clear();
        return;
    }
    // The long field's line y is row 2y, the short field's row 2y + 1; a field without its pair is shown on both.
    const bool long_field = texture.lof;
    const std::vector<uint32_t> &other = p.before.size() == p.field.size() && p.before_long != long_field ? p.before : p.field;
    p.lines = 2 * height;
    p.picture.resize((size_t)PICTURE_WIDTH * (size_t)p.lines);
    for (int row = 0; row < p.lines; row++) {
        const std::vector<uint32_t> &from = (row % 2 == 0) == long_field ? p.field : other;
        std::copy_n(from.data() + (size_t)(row / 2) * PICTURE_WIDTH, PICTURE_WIDTH, p.picture.data() + (size_t)row * PICTURE_WIDTH);
    }
    p.before.swap(p.field);
    p.before_long = long_field;
}

void Machine::pad(unsigned bits) {
    Joystick &joy = parts->amiga->controlPort2.joystick;
    const unsigned moved = bits ^ parts->pad;
    auto axis = [&](unsigned minus, unsigned plus, GamePadAction to_minus, GamePadAction to_plus, GamePadAction release) {
        if (!(moved & (minus | plus))) return;
        const int way = (bits & plus ? 1 : 0) - (bits & minus ? 1 : 0);
        joy.trigger(way < 0 ? to_minus : way > 0 ? to_plus : release);
    };
    axis(RR_AMIGA_JOY_LEFT, RR_AMIGA_JOY_RIGHT, GamePadAction::PULL_LEFT, GamePadAction::PULL_RIGHT, GamePadAction::RELEASE_X);
    axis(RR_AMIGA_JOY_UP, RR_AMIGA_JOY_DOWN, GamePadAction::PULL_UP, GamePadAction::PULL_DOWN, GamePadAction::RELEASE_Y);
    if (moved & RR_AMIGA_JOY_FIRE) joy.trigger(bits & RR_AMIGA_JOY_FIRE ? GamePadAction::PRESS_FIRE : GamePadAction::RELEASE_FIRE);
    if (moved & RR_AMIGA_JOY_FIRE2) joy.trigger(bits & RR_AMIGA_JOY_FIRE2 ? GamePadAction::PRESS_FIRE2 : GamePadAction::RELEASE_FIRE2);
    if (moved & RR_AMIGA_JOY_CD32) {
        const bool held[5] = {(bits & RR_AMIGA_JOY_YELLOW) != 0, (bits & RR_AMIGA_JOY_GREEN) != 0, (bits & RR_AMIGA_JOY_FORWARD) != 0,
                              (bits & RR_AMIGA_JOY_REVERSE) != 0, (bits & RR_AMIGA_JOY_PLAY) != 0};
        joy.rrSetCd32Held(held);
    }
    parts->pad = bits;
}

uint64_t Machine::frames() const { return parts->frames; }
const std::vector<uint32_t> &Machine::picture() const { return parts->picture; }
int Machine::picture_lines() const { return parts->lines; }
const std::vector<int16_t> &Machine::sound() const { return parts->sound; }
uint32_t Machine::pc() const { return parts->amiga->cpu.getPC() & 0xFFFFFF; }
Akiko &Machine::akiko() { return *parts->akiko; }


Code &Machine::code() { return *parts->code; }

void Machine::write_memory(const std::string &path) const {
    std::ofstream out(path, std::ios::binary);
    const uint32_t size = (uint32_t)parts->amiga->mem.chipRamSize();
    const char head[8] = {0, 0, 0, 0, (char)(size >> 24), (char)(size >> 16), (char)(size >> 8), (char)size};
    out.write(head, sizeof head);
    out.write((const char *)parts->amiga->mem.chip, size);
    if (!out.flush()) throw std::runtime_error("cannot write " + path);
}

uint64_t Machine::digest() const {
    uint64_t h = 14695981039346656037ull;
    auto add = [&](const void *data, size_t size) {     // FNV-1a over 8 bytes at a time: a whole memory for every frame
        const uint8_t *p = (const uint8_t *)data;
        for (; size >= 8; size -= 8, p += 8) { uint64_t v; std::memcpy(&v, p, 8); h = (h ^ v) * 1099511628211ull; h ^= h >> 29; }
        while (size--) h = (h ^ *p++) * 1099511628211ull;
    };
    const Amiga &amiga = *parts->amiga;
    add(parts->picture.data(), parts->picture.size() * sizeof(uint32_t));
    add(parts->sound.data(), parts->sound.size() * sizeof(int16_t));
    add(amiga.mem.chip, (size_t)amiga.mem.chipRamSize());
    uint32_t registers[18];
    for (int i = 0; i < 8; i++) { registers[i] = amiga.cpu.getD(i); registers[8 + i] = amiga.cpu.getA(i); }
    registers[16] = amiga.cpu.getPC0();
    registers[17] = amiga.cpu.getSR();
    add(registers, sizeof registers);
    const int64_t clock = parts->now();
    add(&clock, sizeof clock);
    const auto saves = parts->akiko->eeprom.image();
    add(saves.data(), saves.size());
    return h;
}

}
