/* The pack of a game on PSXRecomp: see psxr_pack.hpp. The format is retrorecomp/psx_pack.py's. */
#include "psxr_pack.hpp"
#include <cstdint>
#include <cstring>
#include <set>
#include <sstream>
#include <string>
#include <vector>
#include <zlib.h>
#undef ifstream

namespace fs = std::filesystem;
namespace {
constexpr uint32_t BLOCK = 16 * 2352;           /* an EBOOT's block, and what is read at once of a raw image */
struct Block { uint32_t offset, size; };
struct Entry {
    std::string name;
    uint64_t offset = 0, size = 0;              /* raw: its bytes in the program; pbp: the image, and the decoded size */
    uint64_t data = 0;                          /* pbp: what the offsets of its blocks count from */
    std::vector<Block> blocks;                  /* pbp */
};
fs::path program, names;
std::vector<Entry> entries;

bool read_at(std::filebuf &file, uint64_t offset, void *out, size_t size) {
    return file.pubseekpos(std::streampos(std::streamoff(offset)), std::ios_base::in) != std::streampos(std::streamoff(-1)) &&
           file.sgetn(static_cast<char *>(out), std::streamsize(size)) == std::streamsize(size);
}
uint64_t little(const uint8_t *p, int bytes) {
    uint64_t value = 0;
    while (bytes--) value = value << 8 | p[bytes];
    return value;
}

class Image : public std::streambuf {
    std::filebuf file;
    const Entry &entry;
    std::vector<char> block = std::vector<char>(BLOCK);
    std::vector<uint8_t> stored;
    z_stream inflater{};
    bool inflating = false;
    uint64_t from = 0;                          /* where the block that is held starts; none held: the position itself */

    uint64_t position() const { return from + uint64_t(gptr() - eback()); }
    bool load(uint64_t index) {
        if (entry.blocks.empty()) {
            const uint64_t at = index * BLOCK;
            return read_at(file, entry.offset + at, block.data(), size_t(std::min<uint64_t>(BLOCK, entry.size - at)));
        }
        const Block held = entry.blocks[size_t(index)];
        if (held.size == BLOCK) return read_at(file, entry.data + held.offset, block.data(), BLOCK);
        stored.resize(held.size);
        if (!read_at(file, entry.data + held.offset, stored.data(), held.size)) return false;
        if (inflating ? inflateReset(&inflater) != Z_OK : inflateInit2(&inflater, -15) != Z_OK) return false;
        inflating = true;
        inflater.next_in = stored.data();
        inflater.avail_in = held.size;
        inflater.next_out = reinterpret_cast<Bytef *>(block.data());
        inflater.avail_out = BLOCK;
        const int said = inflate(&inflater, Z_FINISH);
        if (said != Z_STREAM_END && said != Z_OK && said != Z_BUF_ERROR) return false;
        std::memset(block.data() + (BLOCK - inflater.avail_out), 0, inflater.avail_out);
        return true;
    }
protected:
    int_type underflow() override {
        const uint64_t at = position(), index = at / BLOCK;
        if (at >= entry.size) return traits_type::eof();
        setg(nullptr, nullptr, nullptr);
        from = at;
        if (!load(index)) return traits_type::eof();
        from = index * BLOCK;
        setg(block.data(), block.data() + (at - from), block.data() + std::min<uint64_t>(BLOCK, entry.size - from));
        return traits_type::to_int_type(*gptr());
    }
    pos_type seekoff(off_type offset, std::ios_base::seekdir way, std::ios_base::openmode) override {
        const int64_t base = way == std::ios_base::beg ? 0 : way == std::ios_base::cur ? int64_t(position()) : int64_t(entry.size);
        const int64_t to = base + offset;
        if (to < 0) return pos_type(off_type(-1));
        if (eback() && uint64_t(to) >= from && uint64_t(to) < from + uint64_t(egptr() - eback())) setg(eback(), eback() + (uint64_t(to) - from), egptr());
        else { setg(nullptr, nullptr, nullptr); from = uint64_t(to); }
        return pos_type(off_type(to));
    }
    pos_type seekpos(pos_type to, std::ios_base::openmode mode) override { return seekoff(off_type(to), std::ios_base::beg, mode); }
public:
    explicit Image(const Entry &named) : entry(named) { file.open(program, std::ios_base::in | std::ios_base::binary); }
    ~Image() override { if (inflating) inflateEnd(&inflater); }
    bool opened() const { return file.is_open(); }
};

bool read_blocks(std::filebuf &file, Entry &entry, uint64_t count) {
    if (!count || count > (1u << 20) || entry.size > count * BLOCK) return false;
    std::vector<uint8_t> table(size_t(count) * 32);
    if (!read_at(file, entry.offset + 0x4000, table.data(), table.size())) return false;
    for (size_t at = 0; at < table.size(); at += 32) {
        entry.blocks.push_back({uint32_t(little(&table[at], 4)), uint32_t(little(&table[at + 4], 2))});
        if (!entry.blocks.back().size || entry.blocks.back().size > BLOCK) return false;
    }
    return true;
}
bool image(const std::string &name) { return name.size() > 4 && name.compare(name.size() - 4, 4, ".bin") == 0; }

/* A file of the engine's folder, written when it does not hold that already. */
bool write_name(const fs::path &file, const std::string &text) {
    std::ostringstream there;
    std::error_code none;
    if (fs::file_size(file, none) == text.size() && !none) {
        std::filebuf read;
        if (text.empty()) return true;
        if (read.open(file, std::ios_base::in | std::ios_base::binary) && there << &read && there.str() == text) return true;
    }
    std::ofstream out(file, std::ios_base::binary | std::ios_base::trunc);
    return bool(out.write(text.data(), std::streamsize(text.size())).flush());
}
}

std::unique_ptr<std::streambuf> rr_psxr::pack_image(const fs::path &path) {
    if (entries.empty() || path.parent_path().lexically_normal() != names) return nullptr;
    const std::string name = path.filename().string();
    for (const Entry &entry : entries) {
        if (entry.name != name) continue;
        auto held = std::make_unique<Image>(entry);
        if (held->opened()) return held;
    }
    return nullptr;
}

/* The names a pack can give (psx_pack.entries): disc1.cue, disc1-2.bin, disc1.sbi, discs.m3u. */
static bool pack_name(const std::string &name) {
    if (name == "discs.m3u") return true;
    size_t at = 4;
    const auto number = [&] { const size_t from = at; while (at < name.size() && name[at] >= '0' && name[at] <= '9') ++at; return at > from; };
    if (name.compare(0, 4, "disc") || !number() || (at < name.size() && name[at] == '-' && (++at, !number()))) return false;
    const std::string kind = name.substr(at);
    return kind == ".cue" || kind == ".bin" || kind == ".sbi";
}

/* 1: opened. 0: the file is not whole. -1: the folder cannot be written. */
extern "C" int rr_pack_open(const char *file, const char *folder) {
    program = fs::u8path(file);
    names = fs::u8path(folder).lexically_normal();
    std::filebuf self;
    uint8_t trailer[24];
    std::error_code failed;
    const uint64_t size = fs::file_size(program, failed);
    if (failed || size < sizeof trailer || !self.open(program, std::ios_base::in | std::ios_base::binary) ||
        !read_at(self, size - sizeof trailer, trailer, sizeof trailer) || std::memcmp(trailer, "RRPSXPK1", 8)) return 0;
    const uint64_t at = little(trailer + 8, 8), length = little(trailer + 16, 8);
    if (!length || length > (1u << 20) || at > size || at + length + sizeof trailer != size) return 0;
    std::string text(size_t(length), 0);
    if (!read_at(self, at, text.data(), text.size())) return 0;
    fs::create_directories(names, failed);
    std::istringstream lines(text);
    std::string line, word, kind;
    if (!std::getline(lines, line) || line != "RRPSX-PACK 1") return 0;
    std::vector<Entry> found;
    std::set<std::string> given;
    while (std::getline(lines, line)) {
        std::istringstream words(line);
        if (!(words >> word) || word != "file") continue;                /* `disc`: the names of the sheets are in the program */
        Entry entry;
        int source;
        uint64_t count = 0;
        if (!(words >> entry.name >> kind >> source >> entry.offset) || source != 0 || entry.name.find_first_of("/\\:") != std::string::npos) return 0;
        if (kind == "pbp" ? !(words >> entry.data >> count >> entry.size) || !read_blocks(self, entry, count)
                          : kind != "raw" || !(words >> entry.size) || entry.size > at || entry.offset > at - entry.size) return 0;
        std::string held;
        if (!image(entry.name)) {
            if (entry.size > (1u << 20)) return 0;
            held.resize(size_t(entry.size));
            if (!read_at(self, entry.offset, held.data(), held.size())) return 0;
        }
        if (!write_name(names / fs::u8path(entry.name), held)) return -1;
        given.insert(entry.name);
        if (image(entry.name)) found.push_back(std::move(entry));
    }
    /* The engine reads a protection record (.sbi) that lies beside the sheet: one of an earlier file of this game, which this one no longer has, goes. */
    std::vector<fs::path> gone;
    for (const auto &there : fs::directory_iterator(names, failed)) {
        const auto held = there.path().filename().u8string();       /* char8_t since C++20, which the engine asks for */
        const std::string name(held.begin(), held.end());
        if (pack_name(name) && !given.count(name)) gone.push_back(there.path());
    }
    for (const fs::path &there : gone) if (!fs::remove(there, failed)) return -1;
    entries = std::move(found);
    return !entries.empty();
}
