/* A game's pack read as the engine of PSXRecomp reads an image (native/psxr_machine/psxr_pack.hpp gives std::ifstream to our stream), against the same
 * images as files: whole, then at places at random. check <game> <folder of its names> <folder of the images>. Original Retro-Recomp code: MIT. */
#include "psxr_pack.hpp"
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

int main(int count, char **given) {
    if (count != 4 || rr_pack_open(given[1], given[2]) != 1) { std::puts("refused"); return 1; }
    std::vector<std::ifstream> open;                    /* the engine moves its streams into a list */
    for (const auto &held : std::filesystem::directory_iterator(std::filesystem::u8path(given[2]))) {
        const auto name = held.path().filename(), image = std::filesystem::u8path(given[3]) / name;
        if (name.extension() != ".bin" || name == "bios.bin") continue;        /* no image of the pack */
        open.emplace_back(held.path(), std::ios::binary | std::ios::ate);
        std::ifstream &packed = open.back();
        std::vector<char> room(1 << 16);
        std::ifstream file;                             /* not of the pack: an ordinary file, given its buffer before it opens, as the engine does */
        file.rdbuf()->pubsetbuf(room.data(), std::streamsize(room.size()));
        file.open(image, std::ios::binary);
        const uint64_t size = std::filesystem::file_size(image);
        bool same = packed.is_open() && uint64_t(packed.tellg()) == size && std::filesystem::file_size(held.path()) == 0;
        std::vector<char> a(100000), b(100000);
        const auto alike = [&](uint64_t at, size_t length) {
            packed.clear(); file.clear();
            packed.seekg(std::streamoff(at)); file.seekg(std::streamoff(at));
            const bool there = uint64_t(packed.tellg()) == at;
            packed.read(a.data(), std::streamsize(length)); file.read(b.data(), std::streamsize(length));
            return there && packed.gcount() == file.gcount() && packed.eof() == file.eof() && !std::memcmp(a.data(), b.data(), size_t(file.gcount()));
        };
        for (uint64_t at = 0; same && at <= size; at += a.size()) same = alike(at, a.size());
        uint64_t place = 1;
        for (int n = 0; same && n < 2000; ++n) {
            place = place * 6364136223846793005u + 1442695040888963407u;
            same = alike((place >> 20) % size, 2352);
        }
        std::printf("%s %s\n", name.string().c_str(), same ? "the same" : "OTHER");
    }
    return 0;
}
