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
// The first line and texel of the picture (native/amiga_machine/amiga_session.cpp shows the same part of the screen).
static constexpr int FIRST_LINE_PAL = 32, FIRST_LINE_NTSC = 26, FIRST_TEXEL = 308;

struct Machine::Parts {
    // Never deleted: vAmiga's destructor stops a thread, and this machine has none (the host runs it frame by frame).
    Emulator *emulator = new Emulator;
    Amiga *amiga = nullptr;
    std::unique_ptr<Akiko> akiko;
    bool ntsc = false, held = false;
    unsigned pad = 0;
    uint64_t frames = 0;
    std::vector<uint32_t> picture;
    std::vector<int16_t> sound;
    std::vector<float> mix;

    int64_t now() const { return amiga->agnus.clock; }
    // The interrupt line of Akiko: Paula sees it go down here, and holds the request while it stays down (Paula::setINTREQ).
    void interrupt() {
        const bool down = akiko->irq();
        if (down && !held) amiga->paula.raiseIrq(IrqSource::PORTS);
        held = down;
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
    e.set(Opt::HOST_TEX_FORMAT, (i64)TexFormat::ARGB);
    e.set(Opt::MEM_EXT_START, 0xE0);
    p.amiga = &e.rrMain();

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
    bus.line = [](void *self) { Parts &q = Parts::of(self); q.akiko->advance(q.now()); q.interrupt(); };
    bus.irq = [](void *self) { return Parts::of(self).akiko->irq(); };
    bus.reset = [](void *self) { Parts &q = Parts::of(self); q.akiko->reset(false); q.held = false; };

    rr_overlay_over = false;                            // the Kickstart shows and hides its ROM at 0 by itself
    p.amiga->audioPort.setSampleRate((double)RR_AMIGA_AUDIO_RATE);
    p.amiga->mem.loadRom(kickstart.data(), (isize)kickstart.size());
    p.amiga->mem.loadExt(extended.data(), (isize)extended.size());
    p.amiga->powerOn();
    p.amiga->run();
    p.amiga->controlPort1.setDevice(ControlPortDevice::MOUSE);
    p.amiga->controlPort2.setDevice(ControlPortDevice::JOYSTICK);
    p.amiga->controlPort1.joystick.rrCd32 = p.amiga->controlPort2.joystick.rrCd32 = true;
    p.picture.assign((size_t)RR_AMIGA_PICTURE_WIDTH * (size_t)picture_lines(), 0xFF000000u);
}

Machine::~Machine() { vamiga::rr_akiko_bus = RrAkikoBus{}; }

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
    p.sound.resize(got * 2);
    for (size_t i = 0; i < got * 2; i++) p.sound[i] = (int16_t)std::clamp(p.mix[i] * 32767.0f, -32768.0f, 32767.0f);

    const Texture &texture = amiga.denise.pixelEngine.getStableBuffer();
    const uint32_t *pixels = (const uint32_t *)texture.pixels.ptr;
    const int first = p.ntsc ? FIRST_LINE_NTSC : FIRST_LINE_PAL;
    for (int y = 0; y < picture_lines(); y++) {
        const uint32_t *row = pixels + (size_t)(first + y) * Tex::width + FIRST_TEXEL;
        uint32_t *out = p.picture.data() + (size_t)y * RR_AMIGA_PICTURE_WIDTH;
        for (int x = 0; x < RR_AMIGA_PICTURE_WIDTH; x++) out[x] = 0xFF000000u | row[2 * x];
    }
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
int Machine::picture_lines() const { return parts->ntsc ? RR_AMIGA_PICTURE_LINES_NTSC : RR_AMIGA_PICTURE_LINES_PAL; }
const std::vector<int16_t> &Machine::sound() const { return parts->sound; }
uint32_t Machine::pc() const { return parts->amiga->cpu.getPC() & 0xFFFFFF; }
Akiko &Machine::akiko() { return *parts->akiko; }

}
