/* Retro-Recomp (MIT): the gate tool of the Commodore 64's stage 1a. It drives the staged core frame by frame, without a window, a
   sound device or the emulator's own thread. One process runs one disk; gate.py reads the JSON line it prints at the end.

     c64_gate --kernal F --basic F --char F --dos F --disk F.d64 --load 'name' --frames N [--out DIR] [--ntsc]
              [--shots N]            a picture every N frames (PPM)
              [--save-at N]          save the machine's state at the end of frame N into OUT/state.bin
              [--resume FILE]        begin from such a state (another process) and go on to --frames
              [--reload-at N]        at frame N: save, run 60 frames, load the state back in place, go on (what a rollback does)
              [--cost N]             from frame N: time frames, states and replays (an indication only)

   Everything pressed depends on the frame number and on the frame RUN was typed at, so a run can be repeated and resumed. */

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
    } host;

    std::vector<SamplePair> heard;
    std::vector<string> events;
    std::map<u64, int> pictures;            // distinct pictures of the last 500 frames
    std::vector<u64> recent;
    bool motor = false;
    isize lastTrack = -1, motorFrom = -1, trackMoves = 0, motorPeriods = 0, periodMoves = 0;
    i64 lastShot = -1;
    string typed;

    void note(const string &what) { if (events.size() < 400) events.push_back(std::to_string(host.frame) + " " + what); }

    void rom(const char *name, const Bytes &data) { (void)name; c64.loadRom(RomFile(data.data(), isize(data.size()))); }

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
        typed = "load\"" + option["load"] + "\",8,1\n";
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
            if (host.readyFor == 25) { host.runFrame = host.frame + 1; note("READY, typing RUN: " + screen()); }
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
            if (down) { note("disk change: " + option[what]); c64.drive8.insertDisk(fs::path(option[what]), false); }
            return;
        }
        auto move = what.size() > 1 ? stick.find(what.substr(0, what.size() - 1)) : stick.end();
        if (move != stick.end() && (what.back() == '1' || what.back() == '2')) {
            (what.back() == '1' ? c64.port1 : c64.port2).joystick.trigger(down ? move->second.first : move->second.second);
        } else if (named.count(what)) {
            down ? c64.keyboard.press(named.at(what)) : c64.keyboard.release(named.at(what));
        } else {
            for (auto &key : C64Key::translate(what[0])) down ? c64.keyboard.press(key) : c64.keyboard.release(key);
        }
    }

    /* One whole frame. The core throws at a jammed CPU, in the middle of a frame, which must still end. */
    void frame(bool headless = false)
    {
        auto target = c64.frame + 1;
        while (c64.frame < target) {
            try { emulator.rrFrame(headless); }
            catch (StateChangeException &) {
                if (host.jams++ == 0) note("the CPU is jammed at $" + std::to_string(c64.cpu.getPC0()));
            }
        }
    }

    void drain()
    {
        auto &stream = c64.audioPort.stream;
        heard.clear();
        while (!stream.isEmpty()) heard.push_back(stream.read());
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

    /* A frame as the gate counts it: input, frame, sound, picture. */
    void step()
    {
        input();
        frame();
        host.frame++;
        drain();
        u64 hash = pictureHash();
        host.picture = mix(host.picture, &hash, 8);
        recent.push_back(hash);
        if (recent.size() > 500) recent.erase(recent.begin());
        watchDrive();
        if (trace) fprintf(trace, "%lld %016llx %016llx %lld\n", (long long)host.frame, (unsigned long long)host.picture, (unsigned long long)host.sound, (long long)host.samples);
    }

    FILE *trace = nullptr;              // --trace FILE: the running hashes after each frame

    Bytes save()
    {
        Bytes state(size_t(c64.size()));
        c64.save(state.data());
        return state;
    }
    void load(const Bytes &state) { c64.load(state.data()); }

    u64 stateHash() { auto state = save(); return mix(0xcbf29ce484222325ull, state.data(), state.size()); }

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

    void reload()
    {
        auto state = save();
        u64 before = mix(1, state.data(), state.size());
        Host kept = host;
        for (int i = 0; i < 60; i++) { input(); frame(); host.frame++; drain(); }
        host = kept;
        load(state);
        u64 after = stateHash();
        note(string("in-place reload, same state bytes afterwards: ") + (before == after ? "yes" : "no"));
        motor = c64.drive8.isRotating();
        lastTrack = c64.drive8.getHalftrack();
    }

    string cost()
    {
        auto median = [](std::vector<double> v, double part = 0.5) { std::sort(v.begin(), v.end()); return v.empty() ? 0.0 : v[size_t(part * double(v.size() - 1))]; };
        std::vector<double> drawn, dark, saving, loading, replay, replayDark;
        isize turning = 0;
        for (int i = 0; i < 400; i++) {
            input();
            double t = now(); frame(i & 1); (i & 1 ? dark : drawn).push_back(now() - t);
            host.frame++; drain();
            turning += c64.drive8.isRotating();
        }
        for (int i = 0; i < 40; i++) {
            Host kept = host;
            double t = now(); auto state = save(); saving.push_back(now() - t);
            for (int part = 0; part < 2; part++) {
                t = now(); load(state); loading.push_back(now() - t);
                t = now();
                for (int k = 0; k < 8; k++) { input(); frame(part == 1 && k < 7); host.frame++; drain(); }
                (part ? replayDark : replay).push_back(now() - t);
                host = kept;
            }
            load(state);
            input(); frame(); host.frame++; drain();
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
        gate->start();
        isize frames = number("frames", 3000), shots = number("shots", 0), saveAt = number("save-at", -1), reloadAt = number("reload-at", -1);
        isize costAt = number("cost", -1);
        string costs = "null";

        if (option.count("trace")) gate->trace = fopen(option["trace"].c_str(), "w");
        if (option.count("resume")) gate->readState(option["resume"]);
        while (gate->host.frame < frames) {
            if (!option.count("resume") && gate->host.frame == 30) gate->c64.drive8.insertDisk(fs::path(option["disk"]), false);
            gate->step();
            if (shots && gate->host.frame % shots == 0) gate->shot("shot-" + std::to_string(100000 + gate->host.frame).substr(1) + ".ppm");
            if (gate->host.frame == saveAt) gate->writeState(option["out"] + "/state.bin");
            if (gate->host.frame == reloadAt) gate->reload();
            if (gate->host.frame == costAt) { costs = gate->cost(); break; }
        }

        std::sort(gate->recent.begin(), gate->recent.end());
        isize different = std::unique(gate->recent.begin(), gate->recent.end()) - gate->recent.begin();
        auto &c64 = gate->c64;
        if (gate->trace) fclose(gate->trace);
        if (option.count("last-state")) gate->writeState(option["last-state"]);
        printf("{\"frames\": %lld, \"run_at\": %lld, \"picture\": \"%016llx\", \"sound\": \"%016llx\", \"samples\": %lld, \"machine\": \"%016llx\", "
               "\"ram\": \"%016llx\", \"state\": \"%016llx\", \"different_of_last_500\": %td, \"jams\": %lld, \"at_ready\": %s, \"pc\": %d, "
               "\"motor\": %s, \"motor_periods\": %td, \"track_moves\": %td, \"cost\": %s, \"screen\": %s, \"events\": [",
               (long long)gate->host.frame, (long long)gate->host.runFrame, (unsigned long long)gate->host.picture,
               (unsigned long long)gate->host.sound, (long long)gate->host.samples, (unsigned long long)c64.checksum(true),
               (unsigned long long)mix(7, c64.mem.ram, 65536), (unsigned long long)gate->stateHash(), different, (long long)gate->host.jams,
               gate->atReady() ? "true" : "false", c64.cpu.getPC0(), gate->motor ? "true" : "false", gate->motorPeriods, gate->trackMoves,
               costs.c_str(), jsonText(gate->screen()).c_str());
        for (size_t i = 0; i < gate->events.size(); i++) printf("%s%s", i ? ", " : "", jsonText(gate->events[i]).c_str());
        printf("]}\n");
        fflush(stdout);
        _Exit(0);
    } catch (const std::exception &problem) {
        fprintf(stderr, "c64_gate: %s\n", problem.what());
        return 1;
    }
}
