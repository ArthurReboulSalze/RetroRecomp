// The reference run of the Amiga CD32, or of the CDTV: the machine without a window, started from the player's two ROMs (cd32_machine.h). It writes the
// pictures asked for, the sound, the packets of the drive and one summary line per second. Original Retro-Recomp code, MIT.
//
//   cd32_reference --kickstart FILE --extended FILE --frames N [--disc PACK] [--ntsc] [--nvram FILE] [--shot FRAME FILE.ppm]... [--sound FILE.raw]
//                  [--press FRAME BITS]... [--mouse FRAME DX DY BUTTONS]... [--key FRAME CODE DOWN]... [--trace] [--native] [--hashes FILE] [--observe FILE] [--memory FILE] [--blitter FILE]
//                  [--rewind EVERY] [--restart FRAME]
//
// --native runs the code this build was made with (RR_CD32_GENERATED); --hashes writes four numbers per frame (processor, memory, picture, sound), to compare two runs.
// --rewind keeps a state every so many frames, runs away from it and takes it back; --restart switches the console off and on at a frame.
#include "cd32_disc.h"
#include "cd32_machine.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <fstream>
#include <iterator>
#include <map>

static std::vector<uint8_t> file_bytes(const char *path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error(std::string("cannot read ") + path);
    return std::vector<uint8_t>((std::istreambuf_iterator<char>(in)), {});
}

static void write_picture(const rr_cd32::Machine &machine, const std::string &path) {
    std::ofstream out(path, std::ios::binary);
    out << "P6\n" << rr_cd32::PICTURE_WIDTH << ' ' << machine.picture_lines() << "\n255\n";
    for (uint32_t pixel : machine.picture()) {
        const char rgb[3] = {(char)(pixel >> 16), (char)(pixel >> 8), (char)pixel};
        out.write(rgb, 3);
    }
    if (!out) throw std::runtime_error("cannot write " + path);
}

int main(int count, char **words) try {
    const char *kickstart = nullptr, *extended = nullptr, *nvram = nullptr, *disc = nullptr, *sound = nullptr, *hashes = nullptr, *observe = nullptr, *memory = nullptr, *blitter = nullptr;
    uint64_t frames = 0;
    bool ntsc = false, trace = false, native = false;
    uint64_t rewind = 0, restart = 0;
    std::multimap<uint64_t, std::string> shots;
    std::map<uint64_t, unsigned> presses;
    struct Motion { int dx, dy; unsigned buttons; };
    std::map<uint64_t, Motion> motions;
    std::multimap<uint64_t, std::pair<unsigned, bool>> keys;
    for (int i = 1; i < count; i++) {
        const std::string word = words[i];
        auto next = [&]() -> const char * { if (++i >= count) throw std::runtime_error(word + " needs a value"); return words[i]; };
        if (word == "--kickstart") kickstart = next();
        else if (word == "--extended") extended = next();
        else if (word == "--disc") disc = next();
        else if (word == "--nvram") nvram = next();
        else if (word == "--sound") sound = next();
        else if (word == "--hashes") hashes = next();
        else if (word == "--observe") observe = next();
        else if (word == "--memory") memory = next();
        else if (word == "--blitter") blitter = next();
        else if (word == "--rewind") rewind = std::strtoull(next(), nullptr, 10);
        else if (word == "--restart") restart = std::strtoull(next(), nullptr, 10);
        else if (word == "--native") native = true;
        else if (word == "--frames") frames = std::strtoull(next(), nullptr, 10);
        else if (word == "--shot") { const uint64_t at = std::strtoull(next(), nullptr, 10); shots.emplace(at, next()); }
        else if (word == "--press") { const uint64_t at = std::strtoull(next(), nullptr, 10); presses[at] = (unsigned)std::strtoul(next(), nullptr, 0); }
        else if (word == "--mouse") {
            const uint64_t at = std::strtoull(next(), nullptr, 10);
            const int dx = std::atoi(next()), dy = std::atoi(next());
            motions[at] = {dx, dy, (unsigned)std::strtoul(next(), nullptr, 0)};
        } else if (word == "--key") {
            const uint64_t at = std::strtoull(next(), nullptr, 10);
            const unsigned code = (unsigned)std::strtoul(next(), nullptr, 0);
            keys.emplace(at, std::pair(code, std::atoi(next()) != 0));
        }
        else if (word == "--ntsc") ntsc = true;
        else if (word == "--trace") trace = true;
        else throw std::runtime_error("unknown option " + word);
    }
    if (!kickstart || !extended || !frames) throw std::runtime_error("--kickstart, --extended and --frames are needed");

    std::unique_ptr<rr_cd32::PackDisc> tray;
    if (disc) tray = std::make_unique<rr_cd32::PackDisc>(disc);
    rr_cd32::Machine machine(file_bytes(kickstart), file_bytes(extended), ntsc);
    machine.insert(tray.get());
    if (nvram) {
        std::ifstream saved(nvram, std::ios::binary);
        const std::vector<uint8_t> bytes((std::istreambuf_iterator<char>(saved)), {});
        if (bytes.size() == rr_cd32::model.saves_bytes) machine.board().load_saves(bytes.data());
        else if (!bytes.empty()) throw std::runtime_error("the memory of the saves is not " + std::to_string(rr_cd32::model.saves_bytes) + " bytes");
    }
    const std::vector<uint8_t> kept = machine.board().saves();
    if (trace) {
        machine.board().trace(&machine, [](void *self, bool from_drive, const uint8_t *bytes, int size) {
            std::printf("drive %llu %s", (unsigned long long)static_cast<rr_cd32::Machine *>(self)->frames(), from_drive ? "->" : "<-");
            for (int i = 0; i < size; i++) std::printf(" %02X", bytes[i]);
            std::printf("\n");
        });
    }
    if (native && !machine.code().native(true)) throw std::runtime_error("this build holds no native code");
    machine.code().observe(observe != nullptr);
    std::ofstream pcm, numbers;
    if (hashes) numbers.open(hashes, std::ios::binary);
    if (sound) pcm.open(sound, std::ios::binary);
    size_t audible = 0;
    unsigned pressed = 0;
    for (uint64_t at = 1; at <= frames; at++) {
        if (auto press = presses.find(at); press != presses.end()) machine.pad(pressed = press->second);
        if (auto motion = motions.find(at); motion != motions.end()) machine.mouse(motion->second.dx, motion->second.dy, motion->second.buttons);
        for (auto key = keys.lower_bound(at); key != keys.upper_bound(at); ++key) machine.key(key->second.first, key->second.second);
        // A state kept, half a second of another future with every button held, then the state taken back: the run must go on as if nothing happened.
        if (rewind && at % rewind == 0) {
            std::vector<uint8_t> state(machine.state_bound());
            state.resize(machine.save(state.data(), state.size()));
            const unsigned held = pressed;
            for (int i = 0; i < 25; i++) { machine.pad(2047, 2047); machine.frame(); }
            if (state.empty() || !machine.load(state.data(), state.size())) throw std::runtime_error("the state was not taken back");
            machine.pad(held);
        }
        if (at == restart) { machine.restart(); machine.pad(pressed); }
        machine.frame();
        for (int16_t sample : machine.sound()) audible += sample > 64 || sample < -64;
        if (sound) pcm.write((const char *)machine.sound().data(), (std::streamsize)(machine.sound().size() * sizeof(int16_t)));
        if (hashes) {
            char line[72];
            const auto h = machine.hashes();
            std::snprintf(line, sizeof line, "%016llx %016llx %016llx %016llx\n", (unsigned long long)h.cpu, (unsigned long long)h.ram, (unsigned long long)h.image, (unsigned long long)h.sound);
            numbers << line;
        }
        for (auto shot = shots.lower_bound(at); shot != shots.upper_bound(at); ++shot) write_picture(machine, shot->second);
        if (at % (ntsc ? 60 : 50) == 0) {
            size_t lit = 0;
            for (uint32_t pixel : machine.picture()) lit += (pixel & 0xFFFFFF) != 0;
            std::printf("frame %llu pc %06X lit %zu audible %zu cd %d\n", (unsigned long long)at, machine.pc(), lit, audible, machine.board().playing());
            audible = 0;
        }
    }
    if (observe) machine.code().write_observations(observe);
    if (memory) machine.write_memory(memory);
    if (blitter) machine.code().write_blitter(blitter);
    if (native || observe) {
        const rr_cd32::Counts c = machine.code().counts();
        std::printf("instructions: game %llu native, %llu interpreted; ROM %llu native, %llu interpreted; of the native, %llu swept, %llu translated\n",
                    (unsigned long long)c.game_native, (unsigned long long)c.game_interpreted, (unsigned long long)c.rom_native,
                    (unsigned long long)c.rom_interpreted, (unsigned long long)c.swept, (unsigned long long)c.translated);
    }
    if (const std::vector<uint8_t> image = machine.board().saves(); nvram && image != kept) {
        std::ofstream out(nvram, std::ios::binary);
        out.write((const char *)image.data(), (std::streamsize)image.size());
        std::printf("saves written\n");
    }
    return 0;
} catch (const std::exception &e) {
    std::fprintf(stderr, "cd32_reference: %s\n", e.what());
    return 1;
}
