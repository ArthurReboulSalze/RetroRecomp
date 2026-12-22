// The reference run of the Amiga CD32: the machine without a window, started from the player's two ROMs (cd32_machine.h). It writes the
// pictures asked for, the sound, the packets of the drive and one summary line per second. Original Retro-Recomp code, MIT.
//
//   cd32_reference --kickstart FILE --extended FILE --frames N [--disc PACK] [--ntsc] [--nvram FILE] [--shot FRAME FILE.ppm]... [--sound FILE.raw]
//                  [--press FRAME BITS]... [--trace]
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
    const char *kickstart = nullptr, *extended = nullptr, *nvram = nullptr, *disc = nullptr, *sound = nullptr;
    uint64_t frames = 0;
    bool ntsc = false, trace = false;
    std::multimap<uint64_t, std::string> shots;
    std::map<uint64_t, unsigned> presses;
    for (int i = 1; i < count; i++) {
        const std::string word = words[i];
        auto next = [&]() -> const char * { if (++i >= count) throw std::runtime_error(word + " needs a value"); return words[i]; };
        if (word == "--kickstart") kickstart = next();
        else if (word == "--extended") extended = next();
        else if (word == "--disc") disc = next();
        else if (word == "--nvram") nvram = next();
        else if (word == "--sound") sound = next();
        else if (word == "--frames") frames = std::strtoull(next(), nullptr, 10);
        else if (word == "--shot") { const uint64_t at = std::strtoull(next(), nullptr, 10); shots.emplace(at, next()); }
        else if (word == "--press") { const uint64_t at = std::strtoull(next(), nullptr, 10); presses[at] = (unsigned)std::strtoul(next(), nullptr, 0); }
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
        if (bytes.size() == rr_cd32::Eeprom::CAPACITY) machine.akiko().eeprom.load(bytes.data());
        else if (!bytes.empty()) throw std::runtime_error("the memory of the saves is not 1,024 bytes");
    }
    if (trace) {
        machine.akiko().drive.trace_self = &machine;
        machine.akiko().drive.trace = [](void *self, bool from_drive, const uint8_t *bytes, int size) {
            std::printf("drive %llu %s", (unsigned long long)static_cast<rr_cd32::Machine *>(self)->frames(), from_drive ? "->" : "<-");
            for (int i = 0; i < size; i++) std::printf(" %02X", bytes[i]);
            std::printf("\n");
        };
    }
    std::ofstream pcm;
    if (sound) pcm.open(sound, std::ios::binary);
    size_t audible = 0;
    for (uint64_t at = 1; at <= frames; at++) {
        if (auto press = presses.find(at); press != presses.end()) machine.pad(press->second);
        machine.frame();
        for (int16_t sample : machine.sound()) audible += sample > 64 || sample < -64;
        if (sound) pcm.write((const char *)machine.sound().data(), (std::streamsize)(machine.sound().size() * sizeof(int16_t)));
        for (auto shot = shots.lower_bound(at); shot != shots.upper_bound(at); ++shot) write_picture(machine, shot->second);
        if (at % (ntsc ? 60 : 50) == 0) {
            size_t lit = 0;
            for (uint32_t pixel : machine.picture()) lit += (pixel & 0xFFFFFF) != 0;
            std::printf("frame %llu pc %06X lit %zu audible %zu led %d cd %d\n", (unsigned long long)at, machine.pc(), lit, audible, machine.akiko().drive.led(),
                        machine.akiko().drive.heard_now());
            audible = 0;
        }
    }
    if (nvram && machine.akiko().eeprom.changed()) {
        const auto image = machine.akiko().eeprom.image();
        std::ofstream out(nvram, std::ios::binary);
        out.write((const char *)image.data(), (std::streamsize)image.size());
        std::printf("saves written\n");
    }
    return 0;
} catch (const std::exception &e) {
    std::fprintf(stderr, "cd32_reference: %s\n", e.what());
    return 1;
}
