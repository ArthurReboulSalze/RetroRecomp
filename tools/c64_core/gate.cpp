/* Retro-Recomp (MIT): the gate tool of the Commodore 64 (stages 1a and 1b). It drives the staged core frame by frame, without a window, a
   sound device or the emulator's own thread. One process runs one disk; gate.py reads the JSON line it prints at the end.

     c64_gate --kernal F --basic F --char F --dos F --disk F.d64 --load 'name' --frames N [--out DIR] [--ntsc]
              [--loop original|inverted]  the core's own loop (default) or stage 1b's inverted loop, in the same executable
              [--shots N]            a picture every N frames (PPM)
              [--save-at N]          save the machine's state at the end of frame N into OUT/state.bin
              [--resume FILE]        begin from such a state (another process) and go on to --frames
              [--reload-at N]        at frame N: save, run 60 frames, load the state back in place, go on (what a rollback does)
              [--reload-every N]     every N frames: save, load back at once (states taken in the hook)
              [--headless-every K]   frames whose number is not a multiple of K are not drawn (the core's own power save uses 8)
              [--state-hash]         hash the whole state every frame (in --trace)
              [--type TEXT]          type TEXT at READY instead of the LOAD line (authored test programs; « ; » for a newline)
              [--drive-off-at N] [--drive-on-at N] [--drive9-at N]   switch drive 8, connect drive 9, at the end of frame N
              [--control cpu-first|drive-first|late-input|yield-save]          break one rule of the inverted loop on purpose (positive controls)
              [--cost N]             from frame N: time frames, states and replays (an indication only)

   Everything the host does between frames happens in the core's end-of-frame hook, the last statement of C64::endFrame, in both loops:
   the records (picture, sound, state), the saves, the reads that decide (READY, the drive), then the inputs of the next frame, the
   headless switch and the dispatch. So the inverted loop, which runs on to the next instruction boundary after the hook, acts at the
   same cycles as the original one. Everything pressed depends on the frame number and on the frame RUN was typed at, so a run can be
   repeated and resumed. */

#include "vcconfig.h"
#include "Emulator.h"
#include "C64.h"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <map>
#include <string>
#include <vector>

using namespace vc64;
typedef std::vector<u8> Bytes;

static std::map<string, string> option;
static isize number(const char *name, isize otherwise) { return option.count(name) ? std::stoll(option[name]) : otherwise; }

static Bytes readFile(const string &name)
{
    std::ifstream in(name, std::ios::binary);
    if (!in) { fprintf(stderr, "cannot read %s\n", name.c_str()); exit(2); }
    return Bytes(std::istreambuf_iterator<char>(in), {});
}

static u64 mix(u64 hash, const void *data, size_t size)
{
    auto *p = (const u8 *)data;
    for (; size >= 8; p += 8, size -= 8) { u64 w; memcpy(&w, p, 8); hash = (hash ^ w) * 0x100000001b3ull; hash ^= hash >> 29; }
    while (size--) hash = (hash ^ *p++) * 0x100000001b3ull;
    return hash;
}

static double now()
{
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

struct Gate {

    Emulator emulator;
    C64 &c64 = emulator.rrMain();

    /* What the host itself remembers. It goes beside a saved state, so that another process can carry on. */
    struct Host {
        i64 frame = 0, runFrame = -1, loadSeen = 0, readyFor = 0, jams = 0;
        u64 picture = 0xcbf29ce484222325ull, sound = 0xcbf29ce484222325ull;
        i64 samples = 0;
        u8 stick[2] = { 0, 0 };     // what the player holds on ports 1 and 2: fire 1, up 2, down 4, left 8, right 16
    } host;

    /* What the last frame's hook saw, printed at the end: the machine as the original loop leaves it, whatever the loop. */
    struct Final {
        u64 machine = 0, ram = 0, state = 0;
        bool ready = false;
        u16 pc = 0;
        string screen;
    } final;

    std::vector<SamplePair> heard;
    std::vector<string> events;
    std::vector<u64> recent;                // pictures of the last 500 frames
    bool motor = false;
    isize lastTrack = -1, motorFrom = -1, trackMoves = 0, motorPeriods = 0, periodMoves = 0;
    i64 lastShot = -1;
    string typed;

    bool inverted = false, recording = true, stateHash = false;
    string control;
    i64 frames = 0, shots = 0, saveAt = -1, reloadAt = -1, reloadEvery = 0, headlessEvery = 0;
    i64 driveOffAt = -1, driveOnAt = -1, drive9At = -1;

    // States taken in the hook, and what the host was then
    Bytes held;
    Host heldHost;
    bool holding = false, mediaChanged = false;
    i64 holdsSkipped = 0;           // a state is not loaded back across a disk change or a drive switch (the core refuses it)

    // Stage 1b: where the hook fell, and how far the inverted loop ran past it
    i64 hookClock = 0, tailMax = 0, tailSum = 0, tailCount = 0, jamsInLastCycle = 0, jamsInTail = 0;

    void note(const string &what) { if (events.size() < 400) events.push_back(std::to_string(host.frame) + " " + what); }

    void rom(const char *name, const Bytes &data) { (void)name; c64.loadRom(RomFile(data.data(), isize(data.size()))); }

    static void hook(void *gate) { ((Gate *)gate)->endOfFrame(); }

    void start()
    {
        emulator.initialize();
        emulator.set(option.count("ntsc") ? ConfigScheme::NTSC : ConfigScheme::PAL);
        // The breadbox machine and a plain 1541, and nothing that looks at the clock on the wall.
        emulator.set(Opt::VICII_REVISION, option.count("ntsc") ? i64(VICIIRev::NTSC_6567) : i64(VICIIRev::PAL_6569_R3));
        emulator.set(Opt::SID_REV, i64(SIDRevision::MOS_6581));
        emulator.set(Opt::SID_FILTER, true);
        emulator.set(Opt::AUD_ASR, false);
        emulator.set(Opt::DRV_TYPE, i64(DriveType::VC1541), { DRIVE8 });
        emulator.set(Opt::DRV_CONNECT, false, { DRIVE9 });
        emulator.set(Opt::DRV_AUTO_CONFIG, false, { DRIVE8 });
        if (option.count("no-drive-sleep")) emulator.set(Opt::DRV_POWER_SAVE, false, { DRIVE8 });
        rom("kernal", readFile(option["kernal"]));
        rom("basic", readFile(option["basic"]));
        rom("char", readFile(option["char"]));
        rom("dos", readFile(option["dos"]));
        emulator.set(Opt::DRV_CONNECT, true, { DRIVE8 });        // refused before its ROM is there
        c64.checkReady();
        emulator.rrPowerOn();
        readRoute();
        typed = option.count("type") ? option["type"] : "load\"" + option["load"] + "\",8,1\n";
        std::replace(typed.begin(), typed.end(), ';', '\n');
        c64.rrHook = hook;
        c64.rrHookData = this;
    }

    /* Whether BASIC waits for a line: the KERNAL's input loop, with the cursor blinking. */
    bool atReady()
    {
        u16 pc = c64.cpu.getPC0();
        return pc >= 0xE5CA && pc <= 0xE5D6 && c64.mem.ram[0xCC] == 0 && (c64.cpu.readPort() & 7) == 7;
    }

    string screen()
    {
        string text;
        for (int row = 0; row < 25; row++) {
            string line;
            for (int column = 0; column < 40; column++) {
                int code = c64.mem.ram[0x400 + row * 40 + column] & 0x7F;
                line += code >= 1 && code <= 26 ? char('A' + code - 1) : code >= 32 && code < 64 ? char(code) : code == 0 ? '@' : '.';
            }
            while (!line.empty() && line.back() == ' ') line.pop_back();
            if (!line.empty()) text += (text.empty() ? "" : " / ") + line;
        }
        return text;
    }

    /* One character each six frames: down for three, up for three. */
    void type(const string &text, i64 since)
    {
        i64 at = host.frame - since;
        if (at < 0 || at % 3 || at / 6 >= isize(text.size())) return;
        for (auto &key : C64Key::translate(text[size_t(at / 6)])) at % 6 == 0 ? c64.keyboard.press(key) : c64.keyboard.release(key);
    }

    void input()
    {
        type(typed, 160);
        if (host.runFrame < 0) {
            host.readyFor = host.frame > 160 + 6 * isize(typed.size()) + 60 && atReady() ? host.readyFor + 1 : 0;
            if (host.readyFor == 25 && !option.count("type")) { host.runFrame = host.frame + 1; note("READY, typing RUN: " + screen()); }
        } else {
            type("run\n", host.runFrame);
        }
        // Then the disk's own answers, at frames counted from RUN: « 400 space,600 n,900 fire2,1500 disk ». Without them, or after
        // « 2000 cycle », what a player tries at a crack's intro: Space, fire in port 2, N, fire in port 1 and Return in turn.
        i64 since = host.frame - (host.runFrame < 0 ? 14000 : host.runFrame), cycleFrom = route.empty() ? 300 : -1;
        if (since < 0 || option.count("no-keys")) return;
        for (auto &[when, what] : route) {
            if (what == "cycle") cycleFrom = when;
            else if (since == when || since == when + 8) press(what, since == when);
        }
        since -= cycleFrom;
        static const char *turn[] = { "space", "fire2", "n", "fire1", "return" };
        if (cycleFrom >= 0 && since >= 0 && (since % 100 == 0 || since % 100 == 8)) press(turn[since / 100 % 5], since % 100 == 0);
    }

    std::vector<std::pair<i64, string>> route;

    void readRoute()
    {
        std::stringstream in(option["route"]);
        string part;
        while (std::getline(in, part, ',')) { std::stringstream one(part); i64 when; string what; one >> when >> what; route.push_back({ when, what }); }
    }

    void press(const string &what, bool down)
    {
        static const std::map<string, C64Key> named = {
            { "space", C64Key::space }, { "return", C64Key::ret }, { "stop", C64Key::runStop }, { "f1", C64Key::F1F2 }, { "f3", C64Key::F3F4 },
            { "f5", C64Key::F5F6 }, { "f7", C64Key::F7F8 }, { "down", C64Key::curUpDown }, { "commodore", C64Key::commodore } };
        static const std::map<string, std::pair<GamePadAction, GamePadAction>> stick = {
            { "fire", { GamePadAction::PRESS_FIRE, GamePadAction::RELEASE_FIRE } }, { "up", { GamePadAction::PULL_UP, GamePadAction::RELEASE_Y } },
            { "down", { GamePadAction::PULL_DOWN, GamePadAction::RELEASE_Y } }, { "left", { GamePadAction::PULL_LEFT, GamePadAction::RELEASE_X } },
            { "right", { GamePadAction::PULL_RIGHT, GamePadAction::RELEASE_X } } };
        if (what.rfind("disk", 0) == 0) {
            if (down) { note("disk change: " + option[what]); c64.drive8.insertDisk(fs::path(option[what]), false); mediaChanged = true; }
            return;
        }
        auto move = what.size() > 1 ? stick.find(what.substr(0, what.size() - 1)) : stick.end();
        if (move != stick.end() && (what.back() == '1' || what.back() == '2')) {
            (what.back() == '1' ? c64.port1 : c64.port2).joystick.trigger(down ? move->second.first : move->second.second);
            static const std::map<string, std::pair<u8, u8>> bits = { { "fire", { 1, 1 } }, { "up", { 2, 6 } }, { "down", { 4, 6 } },
                                                                      { "left", { 8, 24 } }, { "right", { 16, 24 } } };
            auto &held = host.stick[what.back() - '1'];
            auto [bit, axis] = bits.at(what.substr(0, what.size() - 1));
            held = down ? u8((held & ~axis) | bit) : u8(held & ~axis);
        } else if (named.count(what)) {
            down ? c64.keyboard.press(named.at(what)) : c64.keyboard.release(named.at(what));
        } else {
            for (auto &key : C64Key::translate(what[0])) down ? c64.keyboard.press(key) : c64.keyboard.release(key);
        }
    }

    /* What is done before a frame starts: the disk at frame 30, the inputs, the drives switched by the test, whether the frame is
       drawn, and what the inverted loop runs after the CPU. In the hook, after a load, and once before the first frame. */
    void prepare()
    {
        if (!option.count("resume") && host.frame == 30) { c64.drive8.insertDisk(fs::path(option["disk"]), false); mediaChanged = true; }
        input();
        if (host.frame == driveOffAt || host.frame == driveOnAt || host.frame == drive9At) mediaChanged = true;
        if (host.frame == driveOffAt) { c64.drive8.setOption(Opt::DRV_POWER_SWITCH, false); note("drive 8 switched off"); }
        if (host.frame == driveOnAt) { c64.drive8.setOption(Opt::DRV_POWER_SWITCH, true); note("drive 8 switched on"); }
        if (host.frame == drive9At) { c64.drive9.setOption(Opt::DRV_CONNECT, true); note("drive 9 connected"); }
        c64.setHeadless(headlessEvery > 0 && host.frame % headlessEvery != 0);
        c64.rrDispatch();
    }

    /* The hook: the last statement of C64::endFrame, at the same cycle in both loops. */
    void endOfFrame()
    {
        hookClock = c64.cpu.clock;
        host.frame++;
        drain();
        if (recording) {
            u64 hash = pictureHash();
            host.picture = mix(host.picture, &hash, 8);
            recent.push_back(hash);
            if (recent.size() > 500) recent.erase(recent.begin());
            watchDrive();
            u64 state = stateHash ? hashOf(save()) : 0;
            if (trace) fprintf(trace, "%lld %016llx %016llx %lld %016llx\n", (long long)host.frame, (unsigned long long)host.picture,
                               (unsigned long long)host.sound, (long long)host.samples, (unsigned long long)state);
            if (shots && host.frame % shots == 0) shot("shot-" + std::to_string(100000 + host.frame).substr(1) + ".ppm");
            if (host.frame == saveAt) writeState(option["out"] + "/state.bin");
            if (host.frame >= frames) {
                final = { c64.checksum(true), mix(7, c64.mem.ram, 65536), hashOf(save()), atReady(), c64.cpu.getPC0(), screen() };
            }
        }
        bool hold = (host.frame == reloadAt || (reloadEvery > 0 && host.frame % reloadEvery == 0)) && control != "yield-save";
        if (hold && recording) { held = save(); heldHost = host; holding = true; }
        mediaChanged = false;
        if (control != "late-input") prepare();
        if (holding && mediaChanged) { holding = false; holdsSkipped++; }
    }

    /* One whole frame, in the chosen loop. The core throws at a jammed CPU, in the middle of a frame; the host calls again with
       the same target, so a throw in the frame's last cycle or after it never runs an extra frame. */
    void frame()
    {
        u64 target = c64.frame + 1;
        if (!inverted) {
            while (c64.frame < target) {
                try { emulator.rrFrame(c64.getHeadless()); }
                catch (StateChangeException &) { jammed(); }
            }
            return;
        }
        for (;;) {
            try {
                if (control == "drive-first") {
                    while (c64.frame < target || !c64.cpu.inFetchPhase()) {
                        c64.rrBefore(); c64.rrDrives(); c64.cpu.execute<CPURevision::MOS_6510>(); c64.rrRest();
                    }
                } else if (control == "cpu-first") {
                    while (c64.frame < target || !c64.cpu.inFetchPhase()) {
                        c64.cpu.execute<CPURevision::MOS_6510>(); c64.rrBefore(); c64.rrDrives(); c64.rrRest();
                    }
                } else {
                    c64.rrRunFrame(target);
                }
                break;
            } catch (StateChangeException &) {
                if (c64.frame >= target) (hookClock == i64(c64.cpu.clock) ? jamsInLastCycle : jamsInTail)++;
                jammed();
                c64.rrDispatch();
            }
        }
        i64 tail = i64(c64.cpu.clock) - hookClock;
        tailMax = std::max(tailMax, tail); tailSum += tail; tailCount++;
        if (control == "late-input") prepare();
    }

    void jammed() { if (host.jams++ == 0) note("the CPU is jammed at $" + std::to_string(c64.cpu.getPC0())); }

    /* A frame as the gate counts it; the hook did the rest. Then a state held in the hook is loaded back here, between two calls. */
    void step()
    {
        frame();
        if (control == "yield-save" && (host.frame == reloadAt || (reloadEvery > 0 && host.frame % reloadEvery == 0))) {
            load(save());                   // the positive control: a state taken at the yield, not in the hook
            return;
        }
        if (!holding) return;
        holding = false;
        if (host.frame == reloadAt) {
            recording = false;
            for (int i = 0; i < 60; i++) frame();
            recording = true;
        }
        host = heldHost;
        load(held);
        prepare();
    }

    void drain()
    {
        auto &stream = c64.audioPort.stream;
        heard.clear();
        while (!stream.isEmpty()) heard.push_back(stream.read());
        if (!recording) return;
        host.sound = mix(host.sound, heard.data(), heard.size() * sizeof(SamplePair));
        host.samples += isize(heard.size());
    }

    u64 pictureHash()
    {
        auto &texture = c64.videoPort.getTexture();
        u64 hash = 0xcbf29ce484222325ull;
        for (isize y = PAL::FIRST_VISIBLE_LINE; y < PAL::FIRST_VISIBLE_LINE + (c64.vic.pal() ? 284 : 234); y++)
            hash = mix(hash, texture.pixels.ptr + y * Texture::width + PAL::FIRST_VISIBLE_PIXEL, PAL::VISIBLE_PIXELS * 4);
        return hash;
    }

    void shot(const string &name)
    {
        auto &texture = c64.videoPort.getTexture();
        isize lines = c64.vic.pal() ? 284 : 234;
        std::ofstream out(option["out"] + "/" + name, std::ios::binary);
        out << "P6\n" << PAL::VISIBLE_PIXELS << " " << lines << "\n255\n";
        for (isize y = 0; y < lines; y++)
            for (isize x = 0; x < PAL::VISIBLE_PIXELS; x++) {
                u32 p = texture.pixels.ptr[(y + PAL::FIRST_VISIBLE_LINE) * Texture::width + x + PAL::FIRST_VISIBLE_PIXEL];
                out.put(char(p)).put(char(p >> 8)).put(char(p >> 16));
            }
        lastShot = host.frame;
    }

    void watchDrive()
    {
        bool turning = c64.drive8.isRotating();
        isize track = c64.drive8.getHalftrack();
        if (track != lastTrack) { trackMoves++; periodMoves++; lastTrack = track; }
        if (turning && !motor) { motorFrom = host.frame; periodMoves = 0; motorPeriods++; }
        if (!turning && motor) note("drive stopped after " + std::to_string(host.frame - motorFrom) + " frames, " + std::to_string(periodMoves)
                                    + " half-track moves, track " + std::to_string(c64.drive8.getTrack()));
        motor = turning;
    }

    FILE *trace = nullptr;              // --trace FILE: the running hashes after each frame

    Bytes save()
    {
        Bytes state(size_t(c64.size()));
        c64.save(state.data());
        return state;
    }
    /* A snapshot load releases the joysticks (JoystickBase.cpp: the port's state is the host's, not the machine's), so the host
       holds again what the player holds. Without it a load while fire is held lets go of fire (found by T3 on Mayhem, frame 5673). */
    void load(const Bytes &state)
    {
        c64.load(state.data());
        for (int p = 0; p < 2; p++) {
            auto &stick = (p == 0 ? c64.port1 : c64.port2).joystick;
            u8 held = host.stick[p];
            if (held & 1) stick.trigger(GamePadAction::PRESS_FIRE);
            if (held & 6) stick.trigger(held & 2 ? GamePadAction::PULL_UP : GamePadAction::PULL_DOWN);
            if (held & 24) stick.trigger(held & 8 ? GamePadAction::PULL_LEFT : GamePadAction::PULL_RIGHT);
        }
    }

    static u64 hashOf(const Bytes &state) { return mix(0xcbf29ce484222325ull, state.data(), state.size()); }

    void writeState(const string &name)
    {
        auto state = save();
        std::ofstream out(name, std::ios::binary);
        out.write((char *)&host, sizeof host);
        out.write((char *)state.data(), std::streamsize(state.size()));
        note("state saved: " + std::to_string(state.size()) + " bytes, motor " + std::to_string(motor) + ", track " + std::to_string(c64.drive8.getTrack()));
    }

    void readState(const string &name)
    {
        auto file = readFile(name);
        memcpy(&host, file.data(), sizeof host);
        load(Bytes(file.begin() + sizeof host, file.end()));
        while (!c64.audioPort.stream.isEmpty()) c64.audioPort.stream.read();        // the silence a new sound buffer is filled with, not the machine's
        motor = c64.drive8.isRotating();
        lastTrack = c64.drive8.getHalftrack();
        motorFrom = host.frame;
    }

    /* An indication only. States are taken between two calls here (timing, nothing compared). */
    string cost()
    {
        auto median = [](std::vector<double> v, double part = 0.5) { std::sort(v.begin(), v.end()); return v.empty() ? 0.0 : v[size_t(part * double(v.size() - 1))]; };
        std::vector<double> drawn, dark, saving, loading, replay, replayDark;
        isize turning = 0;
        for (int i = 0; i < 400; i++) {
            c64.setHeadless(i & 1);
            double t = now(); frame(); (i & 1 ? dark : drawn).push_back(now() - t);
            turning += c64.drive8.isRotating();
        }
        for (int i = 0; i < 40; i++) {
            Host kept = host;
            double t = now(); auto state = save(); saving.push_back(now() - t);
            for (int part = 0; part < 2; part++) {
                t = now(); load(state); loading.push_back(now() - t);
                t = now();
                for (int k = 0; k < 8; k++) { c64.setHeadless(part == 1 && k < 7); frame(); }
                (part ? replayDark : replay).push_back(now() - t);
                host = kept;
            }
            load(state); c64.setHeadless(false); c64.rrDispatch();
            frame();
        }
        char text[700];
        snprintf(text, sizeof text,
                 "{\"frames_with_the_drive_turning\": %td, \"of\": 400, \"state_bytes\": %td, \"frame_ms\": %.3f, \"frame_p99_ms\": %.3f, "
                 "\"frame_undrawn_ms\": %.3f, \"save_ms\": %.3f, \"load_ms\": %.3f, \"replay8_ms\": %.3f, \"replay8_p95_ms\": %.3f, "
                 "\"replay8_last_drawn_ms\": %.3f}",
                 turning, isize(c64.size()), median(drawn), median(drawn, 0.99), median(dark), median(saving), median(loading),
                 median(replay), median(replay, 0.95), median(replayDark));
        return text;
    }
};

static string jsonText(const string &text)
{
    string out = "\"";
    for (char c : text) { if (c == '"' || c == '\\') out += '\\'; if (u8(c) >= 32) out += c; }
    return out + "\"";
}

int main(int count, char **argument)
{
    for (int i = 1; i < count; i++) {
        string name = argument[i] + 2;
        option[name] = i + 1 < count && strncmp(argument[i + 1], "--", 2) ? argument[++i] : "1";
    }
    try {
        auto gate = std::make_unique<Gate>();
        auto &g = *gate;
        g.start();
        g.frames = number("frames", 3000); g.shots = number("shots", 0); g.saveAt = number("save-at", -1);
        g.reloadAt = number("reload-at", -1); g.reloadEvery = number("reload-every", 0); g.headlessEvery = number("headless-every", 0);
        g.driveOffAt = number("drive-off-at", -1); g.driveOnAt = number("drive-on-at", -1); g.drive9At = number("drive9-at", -1);
        g.inverted = option.count("loop") && option["loop"] == "inverted";
        g.stateHash = option.count("state-hash") != 0;
        g.control = option.count("control") ? option["control"] : "";
        isize costAt = number("cost", -1);
        string costs = "null";

        if (option.count("trace")) g.trace = fopen(option["trace"].c_str(), "w");
        if (option.count("resume")) g.readState(option["resume"]);
        g.prepare();
        while (g.host.frame < g.frames) {
            g.step();
            if (g.host.frame == costAt) { costs = g.cost(); break; }
        }

        std::sort(g.recent.begin(), g.recent.end());
        isize different = std::unique(g.recent.begin(), g.recent.end()) - g.recent.begin();
        if (g.trace) fclose(g.trace);
        if (option.count("last-state")) g.writeState(option["last-state"]);
        printf("{\"frames\": %lld, \"loop\": \"%s\", \"run_at\": %lld, \"picture\": \"%016llx\", \"sound\": \"%016llx\", \"samples\": %lld, "
               "\"machine\": \"%016llx\", \"ram\": \"%016llx\", \"state\": \"%016llx\", \"different_of_last_500\": %td, \"jams\": %lld, "
               "\"jams_in_last_cycle\": %lld, \"jams_in_tail\": %lld, \"holds_skipped\": %lld, \"tail_max\": %lld, \"tail_mean\": %.2f, \"at_ready\": %s, \"pc\": %d, "
               "\"motor\": %s, \"motor_periods\": %td, \"track_moves\": %td, \"cost\": %s, \"screen\": %s, \"events\": [",
               (long long)g.host.frame, g.inverted ? "inverted" : "original", (long long)g.host.runFrame, (unsigned long long)g.host.picture,
               (unsigned long long)g.host.sound, (long long)g.host.samples, (unsigned long long)g.final.machine,
               (unsigned long long)g.final.ram, (unsigned long long)g.final.state, different, (long long)g.host.jams,
               (long long)g.jamsInLastCycle, (long long)g.jamsInTail, (long long)g.holdsSkipped, (long long)g.tailMax,
               g.tailCount ? double(g.tailSum) / double(g.tailCount) : 0.0, g.final.ready ? "true" : "false", g.final.pc,
               g.motor ? "true" : "false", g.motorPeriods, g.trackMoves, costs.c_str(), jsonText(g.final.screen).c_str());
        for (size_t i = 0; i < g.events.size(); i++) printf("%s%s", i ? ", " : "", jsonText(g.events[i]).c_str());
        printf("]}\n");
        fflush(stdout);
        _Exit(0);
    } catch (const std::exception &problem) {
        fprintf(stderr, "c64_gate: %s\n", problem.what());
        return 1;
    }
}
