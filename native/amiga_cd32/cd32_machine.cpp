// The Amiga CD32 and the CDTV (see cd32_machine.h). Original Retro-Recomp code, MIT; links vAmiga Core (MPL-2.0).
#include "vaconfig.h"
#include "Emulator.h"
#include "Amiga.h"

#include "cd32_machine.h"
#include "cd32_sound.h"

#include <algorithm>
#include <cstring>
#include <fstream>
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
    explicit Parts(bool ntsc) : view(PICTURE_WIDTH, ntsc ? PICTURE_LINES_NTSC : PICTURE_LINES_PAL, ntsc) {}
    View view;
    // Never deleted: vAmiga's destructor stops a thread, and this machine has none (the host runs it frame by frame).
    Emulator *emulator = new Emulator;
    Amiga *amiga = nullptr;
    std::unique_ptr<Board> board;
    std::unique_ptr<Code> code;
    bool ntsc = false, held = false;
    unsigned pad = 0, second = 0;                       // held; `second_in`: port 1 has the second player's pad and no longer a mouse
    bool second_in = false;
    int port1 = 0;                                      // the player's choice for it (Machine::port1)
    unsigned buttons = 0;                               // of the mouse
    Disc *disc = nullptr;
    std::vector<uint8_t> beginning;                     // the machine as it was switched on (restart)
    uint64_t frames = 0;
    std::vector<uint32_t> picture, field, before;       // what is shown; this frame's lines, and the last frame's while interlaced
    int lines = 0;                                      // of `picture`
    bool before_long = false;
    std::vector<int16_t> sound;
    std::vector<float> mix;

    int64_t now() const { return amiga->agnus.clock; }
    void plug(bool pad) {
        if (second_in == pad) return;
        second_in = pad;
        amiga->controlPort1.setDevice(pad ? ControlPortDevice::JOYSTICK : ControlPortDevice::MOUSE);
    }
    // The interrupt line of the board: Paula sees it go down here, and holds the request while it stays down (Paula::setINTREQ).
    void interrupt() {
        const bool down = board->irq();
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
    // The rows of the next picture already drawn: a frame ends between two instructions, some lines into the next one when the last of
    // them waited for the bus, and no snapshot of the Core keeps its textures (as amiga_session.cpp).
    int first_line() const { return ntsc ? FIRST_LINE_NTSC : FIRST_LINE_PAL; }
    int height() const { return ntsc ? PICTURE_LINES_NTSC : PICTURE_LINES_PAL; }
    int rows_drawn() const {
        const auto &pos = amiga->agnus.pos;
        return std::clamp((int)pos.v - (pos.h >= 0x12 ? 1 : 2) + 1 - first_line(), 0, height());
    }
    uint32_t *working_row(int y) const {
        return (uint32_t *)amiga->denise.pixelEngine.getWorkingBuffer().pixels.ptr + (size_t)(first_line() + y) * Tex::width + FIRST_TEXEL;
    }
    void hold(Joystick &joy, unsigned from, unsigned to);
    static Parts &of(void *self) { return *static_cast<Parts *>(self); }
};

Machine::Machine(const std::vector<uint8_t> &kickstart, const std::vector<uint8_t> &extended, bool ntsc) : parts(new Parts(ntsc)) {
    if (kickstart.size() != model.rom_bytes || extended.size() != model.rom_bytes)
        throw std::invalid_argument(std::string(model.name) + ": its Kickstart and its extended ROM are needed, " + std::to_string(model.rom_bytes / 1024) + " KiB each.");
    if (vamiga::rr_akiko_bus.self) throw std::logic_error("One machine per process.");
    Parts &p = *parts;
    Emulator &e = *p.emulator;
    p.ntsc = ntsc;
    e.initialize();
    if (model.cd32) {
        e.set(ConfigScheme::A1200_2MB);                 // the same processor, chips, bus and memory
    } else {
        e.set(ConfigScheme::A500_ECS_1MB);              // the CDTV: a 68000, the Agnus of 1 MiB, and all its memory is chip RAM
        e.set(Opt::MEM_CHIP_RAM, 1024);
        e.set(Opt::MEM_SLOW_RAM, 0);
    }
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
    // The CD32 has no fixed low-pass: only the one the power light switches.
    e.set(Opt::AUD_FILTER_TYPE, (i64)(model.cd32 ? FilterType::A1200 : FilterType::A500));
    e.set(Opt::HOST_TEX_FORMAT, (i64)TexFormat::ARGB);
    e.set(Opt::MEM_EXT_START, model.extended >> 16);
    p.amiga = &e.rrMain();
    p.code = std::make_unique<Code>(*p.amiga);

    rr_cd32::Memory ram;                                // the controller of the drive reaches the chip RAM only
    ram.self = &p;
    ram.read = [](void *self, uint32_t a) -> uint8_t { Amiga &m = *Parts::of(self).amiga; return a < (uint32_t)m.mem.chipRamSize() ? m.mem.chip[a] : 0xFF; };
    ram.write = [](void *self, uint32_t a, uint8_t v) { Amiga &m = *Parts::of(self).amiga; if (a < (uint32_t)m.mem.chipRamSize()) m.mem.patch(a, (u8)v); };
    p.board = model.board(ntsc ? CRYSTAL_NTSC : CRYSTAL_PAL, LINE_CLOCKS, ram);

    RrAkikoBus &bus = vamiga::rr_akiko_bus;
    bus.self = &p;
    bus.cd32 = model.cd32;
    for (const auto &[first, end] : model.claims) for (uint32_t bank = first >> 15; bank < end >> 15; bank++) bus.banks[bank] = true;
    bus.read = [](void *self, u32 a, int size, bool strobe) -> u32 {
        Parts &q = Parts::of(self);
        const u32 value = q.board->read(a, size, q.now(), strobe);
        if (strobe) q.interrupt();
        return value;
    };
    bus.write = [](void *self, u32 a, int size, u32 value) {
        Parts &q = Parts::of(self);
        q.board->write(a, size, value, q.now());
        q.interrupt();
    };
    bus.line = [](void *self) { Parts &q = Parts::of(self); q.board->line(q.now(), vamiga::rr_akiko_bus.heard); q.interrupt(); };
    bus.irq = [](void *self) { return Parts::of(self).board->irq(); };
    bus.reset = [](void *self) { Parts &q = Parts::of(self); q.board->reset(q.now()); q.held = false; rr_overlay_over = false; };

    rr_overlay_over = false;                            // the ROM is at 0 until the Kickstart hides it (amiga_cd32_vamiga.py)
    p.amiga->audioPort.setSampleRate((double)RR_AMIGA_AUDIO_RATE);
    p.amiga->mem.loadRom(kickstart.data(), (isize)kickstart.size());
    p.amiga->mem.loadExt(extended.data(), (isize)extended.size());
    p.amiga->powerOn();
    p.amiga->run();
    p.amiga->controlPort1.setDevice(ControlPortDevice::MOUSE);
    p.amiga->controlPort2.setDevice(ControlPortDevice::JOYSTICK);
    p.amiga->controlPort1.joystick.rrCd32 = p.amiga->controlPort2.joystick.rrCd32 = model.cd32;
    for (isize i = 0; i < RUN_BEHIND_FRAMES + 2; i++) p.blacken(p.amiga->denise.pixelEngine.getStableBuffer(-i));
    p.lines = ntsc ? PICTURE_LINES_NTSC : PICTURE_LINES_PAL;
    p.picture.assign((size_t)PICTURE_WIDTH * (size_t)p.lines, 0xFF000000u);
    // The first frame starts from the loaded copy, as every restart will: the two are then the same run. The first load of all names the Core's
    // empty hard drives, which makes its state longer: the copy to start from again is the second one.
    for (int time = 0; time < 2; time++) {
        p.beginning.resize(state_bound());
        p.beginning.resize(save(p.beginning.data(), p.beginning.size()));
        if (!load(p.beginning.data(), p.beginning.size())) throw std::runtime_error(std::string(model.name) + " could not be started.");
    }
}

Machine::~Machine() { vamiga::rr_akiko_bus = RrAkikoBus{}; }

void Machine::insert(Disc *disc) {
    parts->disc = disc;
    parts->board->insert(disc, parts->now());
}

void Machine::frame() {
    Parts &p = *parts;
    Amiga &amiga = *p.amiga;
    amiga.computeFrame();
    p.frames++;
    Message m;
    std::exception_ptr e;
    // The widest display window of a frame, told when it changes, in super-hires pixels of Denise's counter (as amiga_session.cpp).
    // One that begins at line 0 counts: a game may leave it open all the time (Super Skidmarks). Before the first one is written, its left edge is 0.
    while (amiga.msgQueue.get(m, e)) {
        const auto &window = m.viewport;
        if (m.type != Msg::VIEWPORT || window.hstrt < 8) continue;
        const auto column = [](int edge) { return (edge - HBLANK_MIN * 8 - FIRST_TEXEL) / 2; };
        p.view.window(column(window.hstrt), window.vstrt - p.first_line(), column(window.hstop + 1), window.vstop - p.first_line());
    }
    p.view.frame();

    const size_t count = (size_t)amiga.audioPort.stream.count();
    p.mix.resize(count * 2);
    const size_t got = count ? (size_t)amiga.audioPort.copyInterleaved(p.mix.data(), (isize)count) : 0;
    p.board->sound().render(p.mix.data(), got, PAULA_FULL);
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

void Machine::Parts::hold(Joystick &joy, unsigned from, unsigned bits) {
    const unsigned moved = bits ^ from;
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
}

void Machine::mouse(int dx, int dy, unsigned buttons) {
    Parts &p = *parts;
    if (p.port1 == 2) dx = dy = 0, buttons = 0;
    if (!dx && !dy && buttons == p.buttons) return;
    p.plug(false);
    auto &mouse = p.amiga->controlPort1.mouse;
    if (dx || dy) mouse.setDxDy((double)dx, (double)dy);
    if ((buttons ^ p.buttons) & 1) mouse.trigger(buttons & 1 ? GamePadAction::PRESS_LEFT : GamePadAction::RELEASE_LEFT);
    if ((buttons ^ p.buttons) & 2) mouse.trigger(buttons & 2 ? GamePadAction::PRESS_RIGHT : GamePadAction::RELEASE_RIGHT);
    p.buttons = buttons;
}

void Machine::port1(int mode) { parts->port1 = mode == 1 || mode == 2 ? mode : 0; }
int Machine::port1_device() const { return parts->second_in; }

void Machine::key(unsigned code, bool down) {
    if (code > 127) return;
    auto &keyboard = parts->amiga->keyboard;
    if (down) keyboard.press((KeyCode)code); else keyboard.release((KeyCode)code);
}

void Machine::pad(unsigned bits, unsigned second) {
    Parts &p = *parts;
    p.hold(p.amiga->controlPort2.joystick, p.pad, bits);
    p.pad = bits;
    if (p.port1 == 1) second = 0;
    if (p.port1) p.plug(p.port1 == 2);
    else if (second) p.plug(true);
    p.hold(p.amiga->controlPort1.joystick, p.second, second);
    p.second = second;
}

uint64_t Machine::frames() const { return parts->frames; }
const std::vector<uint32_t> &Machine::picture() const { return parts->picture; }
int Machine::picture_lines() const { return parts->lines; }
const std::vector<int16_t> &Machine::sound() const { return parts->sound; }
const Rect &Machine::shown() const { return parts->view.shown(); }
uint32_t Machine::pc() const { return parts->amiga->cpu.getPC() & 0xFFFFFF; }
Board &Machine::board() { return *parts->board; }
Code &Machine::code() { return *parts->code; }

void Machine::write_memory(const std::string &path) const {
    std::ofstream out(path, std::ios::binary);
    const uint32_t size = (uint32_t)parts->amiga->mem.chipRamSize();
    const char head[8] = {0, 0, 0, 0, (char)(size >> 24), (char)(size >> 16), (char)(size >> 8), (char)size};
    out.write(head, sizeof head);
    out.write((const char *)parts->amiga->mem.chip, size);
    if (!out.flush()) throw std::runtime_error("cannot write " + path);
}

// FNV-1a over 8 bytes at a time: a whole memory for every frame.
static uint64_t wide_hash(const void *data, size_t size, uint64_t h = 14695981039346656037ull) {
    const uint8_t *p = (const uint8_t *)data;
    for (; size >= 8; size -= 8, p += 8) { uint64_t v; std::memcpy(&v, p, 8); h = (h ^ v) * 1099511628211ull; h ^= h >> 29; }
    while (size--) h = (h ^ *p++) * 1099511628211ull;
    return h;
}

Machine::Hashes Machine::hashes() const {
    const Parts &p = *parts;
    const Amiga &amiga = *p.amiga;
    uint32_t registers[18];
    for (int i = 0; i < 8; i++) { registers[i] = amiga.cpu.getD(i); registers[8 + i] = amiga.cpu.getA(i); }
    registers[16] = amiga.cpu.getPC0();
    registers[17] = amiga.cpu.getSR();
    const int64_t clock = p.now();
    const auto saves = p.board->saves();
    return {wide_hash(saves.data(), saves.size(), wide_hash(&clock, sizeof clock, wide_hash(registers, sizeof registers))),
            wide_hash(amiga.mem.chip, (size_t)amiga.mem.chipRamSize()), wide_hash(p.picture.data(), p.picture.size() * sizeof(uint32_t)),
            wide_hash(p.sound.data(), p.sound.size() * sizeof(int16_t))};
}

// ---- the whole machine as bytes. The Core's own walk of its state (as the Amiga's snapshots, amiga_session.cpp), the memory of its sound
// path, what no walk keeps of the next picture, the board and what this file holds.
namespace {
struct StateHead {
    uint32_t magic, core, audio, rows, next_long, before, before_long, mounted, held, heard, overlay_over, pad, second, second_in, buttons;
    uint8_t keys[128];
    uint64_t frames;
};
constexpr uint32_t STATE_MAGIC = 0x32334443;            // "CD32"
constexpr size_t LINE_BYTES = sizeof(Denise::dBuffer), BORDER_BYTES = sizeof(Denise::bBuffer), ROW_BYTES = PICTURE_WIDTH * sizeof(uint32_t);
}

size_t Machine::state_bound() const {
    const Parts &p = *parts;
    return sizeof(StateHead) + (size_t)p.amiga->size() + p.amiga->audioPort.rrAudioBound() + p.board->state_size() + LINE_BYTES + BORDER_BYTES +
           2 * (size_t)p.height() * ROW_BYTES;
}

size_t Machine::save(uint8_t *out, size_t capacity) const {
    Parts &p = *parts;
    Amiga &amiga = *p.amiga;
    if (!out || capacity < state_bound()) return 0;
    StateHead head{};
    size_t at = sizeof head;
    auto put = [&](const void *data, size_t size) { std::memcpy(out + at, data, size); at += size; };
    try {
        amiga.agnus.rrBeforeSave();                     // no event of the disk or batched line is left held back
        const isize core = amiga.rrSave(out + at, (isize)(capacity - at));
        if (core <= 0) return 0;
        head.core = (uint32_t)core;
        at += (size_t)core;
    } catch (std::exception &) {
        return 0;
    }
    const size_t audio = amiga.audioPort.rrSaveAudioTo(out + at, capacity - at);
    if (!audio) return 0;
    head.audio = (uint32_t)audio;
    at += audio;
    p.board->save(out + at);
    at += p.board->state_size();
    put(amiga.denise.dBuffer, LINE_BYTES);
    put(amiga.denise.bBuffer, BORDER_BYTES);
    head.rows = (uint32_t)p.rows_drawn();
    for (int y = 0; y < (int)head.rows; y++) {
        const uint32_t *row = p.working_row(y);
        for (int x = 0; x < PICTURE_WIDTH; x++) put(&row[2 * x], sizeof *row);
    }
    head.before = p.before.empty() ? 0 : 1;
    put(p.before.data(), p.before.size() * sizeof(uint32_t));
    head.magic = STATE_MAGIC;
    head.next_long = amiga.denise.pixelEngine.getWorkingBuffer().lof;
    head.before_long = p.before_long;
    head.mounted = p.board->mounted();
    head.held = p.held;
    head.heard = vamiga::rr_akiko_bus.heard;
    head.overlay_over = rr_overlay_over;
    head.pad = p.pad;
    head.second = p.second;
    head.second_in = p.second_in;
    head.buttons = p.buttons;
    amiga.keyboard.rrKeysDown(head.keys);
    head.frames = p.frames;
    std::memcpy(out, &head, sizeof head);
    return at;
}

bool Machine::load(const uint8_t *in, size_t size) {
    Parts &p = *parts;
    Amiga &amiga = *p.amiga;
    StateHead head;
    if (!in || size < sizeof head) return false;
    std::memcpy(&head, in, sizeof head);
    const size_t field = (size_t)p.height() * PICTURE_WIDTH;
    if (head.magic != STATE_MAGIC || head.rows > (uint32_t)p.height() || head.before > 1 ||
        size != sizeof head + (size_t)head.core + head.audio + p.board->state_size() + LINE_BYTES + BORDER_BYTES + head.rows * ROW_BYTES + head.before * field * sizeof(uint32_t))
        return false;
    const uint8_t *from = in + sizeof head;
    auto take = [&](void *data, size_t bytes) { std::memcpy(data, from, bytes); from += bytes; };
    rr_overlay_over = head.overlay_over != 0;           // before the Core maps its memory again
    try {
        if (amiga.rrLoad(from, (isize)head.core) != (isize)head.core) return false;
        amiga.agnus.rrAfterLoad();
    } catch (std::exception &) {
        return false;
    }
    from += head.core;
    if (!amiga.audioPort.rrLoadAudio(from, head.audio)) return false;
    from += head.audio;
    amiga.audioPort.stream.clear(SamplePair{0, 0});     // the frames after a load hold only what they make
    p.board->load(from, head.mounted != 0, p.disc);
    from += p.board->state_size();
    take(amiga.denise.dBuffer, LINE_BYTES);
    take(amiga.denise.bBuffer, BORDER_BYTES);
    for (isize i = 0; i < RUN_BEHIND_FRAMES + 2; i++) p.blacken(amiga.denise.pixelEngine.getStableBuffer(-i));
    amiga.denise.pixelEngine.getWorkingBuffer().lof = head.next_long != 0;
    for (int y = 0; y < (int)head.rows; y++) {
        uint32_t *row = p.working_row(y);
        for (int x = 0; x < PICTURE_WIDTH; x++) { take(&row[2 * x], sizeof *row); row[2 * x + 1] = row[2 * x]; }
    }
    p.before.resize(head.before ? field : 0);
    take(p.before.data(), p.before.size() * sizeof(uint32_t));
    p.before_long = head.before_long != 0;
    p.held = head.held != 0;
    vamiga::rr_akiko_bus.heard = head.heard != 0;
    p.frames = head.frames;
    // The Core lets go of its pads' directions and first button; the others are let go of here, then what was held is pressed again.
    const bool released[5] = {};
    for (Joystick *joy : {&amiga.controlPort1.joystick, &amiga.controlPort2.joystick}) {
        joy->trigger(GamePadAction::RELEASE_FIRE2);
        joy->rrSetCd32Held(released);
    }
    p.second_in = head.second_in != 0;
    amiga.controlPort1.setDevice(p.second_in ? ControlPortDevice::JOYSTICK : ControlPortDevice::MOUSE);
    p.hold(amiga.controlPort2.joystick, 0, p.pad = head.pad);
    p.hold(amiga.controlPort1.joystick, 0, p.second = head.second);
    p.buttons = head.buttons;
    amiga.keyboard.rrSetKeysDown(head.keys);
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
