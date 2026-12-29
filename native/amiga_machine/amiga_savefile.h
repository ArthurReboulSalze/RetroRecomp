/* How a file an Amiga install saves reaches the player's disk. Original Retro-Recomp code, MIT.
 *
 * Header-only and free of the machine, so a small authored program can check it (tests/test_amiga_resload.py):
 *  - a name the game gives is written below the game's save folder only; a name that is absolute, names a volume or a drive
 *    (a colon), uses a backslash, or has an empty, "." or ".." part is refused, never written elsewhere;
 *  - the bytes go to `<name>.tmp` first and replace the file only once every byte reached the disk, flushed and closed: a disk
 *    that refuses the write (or the close) leaves the earlier file as it was and no half-written one;
 *  - at the clean end of a multiplayer match the host writes the match's saves back once (commit_folder): only the files that
 *    changed, each one's previous bytes kept at the same name in a backup folder beside the save folder, once the new ones are in place. */
#pragma once
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>
#include "../save_read.h"

namespace rr_amiga_savefile {

/* True when `key` (the guest's name, lower-cased, '/' between folders) stays inside the save folder. */
inline bool inside_folder(std::string_view key) {
    if (key.empty() || key.find_first_of(":\\") != key.npos || key.find('\0') != key.npos) return false;
    size_t start = 0;
    for (;;) {
        size_t end = key.find('/', start);
        if (end == key.npos) end = key.size();
        const std::string_view part = key.substr(start, end - start);
        if (part.empty() || part == "." || part == "..") return false;
        if (end == key.size()) return true;
        start = end + 1;
    }
}

inline std::filesystem::path temporary_of(std::filesystem::path target) { target += ".tmp"; return target; }

/* `<target>.tmp` with `data`, every byte on the disk. False (and none left) when anything refused. */
inline bool write_temporary(const std::filesystem::path &target, const std::vector<uint8_t> &data) {
    std::error_code ec;
    std::filesystem::create_directories(target.parent_path(), ec);
    const std::filesystem::path temporary = temporary_of(target);
    bool ok;
    {
        std::ofstream out(temporary, std::ios::binary | std::ios::trunc);
        out.write(reinterpret_cast<const char *>(data.data()), static_cast<std::streamsize>(data.size()));
        out.flush();
        ok = out.good();
        out.close();
        ok = ok && !out.fail();
    }
    if (!ok) std::filesystem::remove(temporary, ec);
    return ok;
}

/* Replaces `target` with `data` through `<target>.tmp`. False (and no temporary left) when anything refused. */
inline bool replace_file(const std::filesystem::path &target, const std::vector<uint8_t> &data) {
    if (!write_temporary(target, data)) return false;
    std::error_code ec, removed;
    std::filesystem::rename(temporary_of(target), target, ec);
    if (ec) std::filesystem::remove(temporary_of(target), removed);
    return !ec;
}

/* The bytes of `file`: no file, read whole, or held by another program (native/save_read.h; `tries` is shared by the files of one start). */
inline RrSaveFound read_save(const std::filesystem::path &file, std::vector<uint8_t> &bytes, unsigned &tries) {
    const RrSaveOpen open = [](const void *path) {
#ifdef _WIN32
        const wchar_t *file = static_cast<const std::filesystem::path *>(path)->c_str();
        return rr_save_opened(_wfopen(file, L"rb"), file);
#else
        return std::fopen(static_cast<const std::filesystem::path *>(path)->c_str(), "rb");
#endif
    };
    uint8_t *data;
    size_t size;
    const RrSaveFound found = rr_save_read_by(open, &file, SIZE_MAX, &tries, &data, &size);
    if (found == RR_SAVE_READ) bytes.assign(data, data + size);
    std::free(data);
    return found;
}

/* The bytes of `file`, or nothing when it is not a regular file that could be read whole. */
inline std::optional<std::vector<uint8_t>> read_file(const std::filesystem::path &file) {
    std::error_code ec;
    std::vector<uint8_t> bytes;
    unsigned once = 1;
    if (!std::filesystem::is_regular_file(file, ec) || read_save(file, bytes, once) != RR_SAVE_READ) return std::nullopt;
    return bytes;
}

/* What the game saved below `folder`, given to `take` with its path; `held` a file that is there and cannot be read (its bytes are empty:
 * they say nothing of what the file holds, and nothing may be written over it). All the held ones share the two seconds of one. False: the folder is not
 * there because its drive or its share is gone; whatever it holds is not known, and nothing may be written below it. */
template <typename Take> inline bool read_folder(const std::filesystem::path &folder, Take take) {
    namespace fs = std::filesystem;
    std::error_code ec;
    if (!fs::is_directory(folder, ec)) {
        std::vector<uint8_t> none;
        unsigned once = 1;
        return read_save(folder / "any", none, once) != RR_SAVE_HELD;
    }
    unsigned tries = RR_SAVE_TRIES;
    for (auto &e : fs::recursive_directory_iterator(folder, ec)) {
        if (!e.is_regular_file(ec) || e.path().extension() == ".tmp") continue;
        std::vector<uint8_t> bytes;
        const RrSaveFound found = read_save(e.path(), bytes, tries);
        if (found != RR_SAVE_NONE) take(e.path(), std::move(bytes), found == RR_SAVE_HELD);
    }
    return true;
}

/* The save folder as a run knows it: each file by the digest of its bytes (FNV-1a), read at the start or written since. */
inline uint64_t digest_of(const std::vector<uint8_t> &bytes) {
    uint64_t h = 14695981039346656037ull;
    for (const uint8_t b : bytes) h = (h ^ b) * 1099511628211ull;
    return h;
}
/* A file the player's system leaves in any folder it shows: no save of a game's. `key`: lower case, '/' between folders. */
inline bool system_file(const std::string &key) {
    const std::string name = key.substr(key.rfind('/') + 1);
    return name == "desktop.ini" || name == "thumbs.db" || name == "ehthumbs.db" || name == ".ds_store" || name == ".directory" || name.rfind("._", 0) == 0;
}
struct Known {
    std::map<std::string, uint64_t> files;
    void put(const std::string &key, const std::vector<uint8_t> &bytes) { files[key] = digest_of(bytes); }
    void drop(const std::string &key) { files.erase(key); }
    uint64_t mark() const {
        std::vector<uint8_t> all;
        for (const auto &f : files) {
            if (f.first.find(".damaged") != f.first.npos || system_file(f.first)) continue;         // a disk's save set aside (amiga_disksave.h): of no game
            all.insert(all.end(), f.first.begin(), f.first.end());
            all.push_back(0);
            for (int b = 0; b < 8; b++) all.push_back(static_cast<uint8_t>(f.second >> (8 * b)));
        }
        return digest_of(all);
    }
};

/* The host's saves at the clean end of a match (RrhkMachine.session_save_commit): `last` holds each name the match saved (key as
 * inside_folder takes it) with its final bytes, or nothing for a file the game removed. A name whose file below `folder` already
 * holds those bytes (or, removed, has no file) is left alone. Otherwise the file there now is copied below `backup` under a temporary
 * name, the new bytes replace it (replace_file) or it is removed, and only then does the copy take its name there, over the backup of the
 * match before (one step, in the order of save_read.h's rr_save_keep): whatever fails on the way, the save and its backup are as they were.
 * A backup that cannot be replaced stays, the copy beside it as `<name>.tmp`. A file that another program holds (all of them share the two
 * seconds of one), or whose copy could not be written, stays as it was. True when every change reached the disk;
 * `changed`: one did. */
inline bool commit_folder(const std::filesystem::path &folder, const std::filesystem::path &backup,
                          const std::map<std::string, std::optional<std::vector<uint8_t>>> &last, bool *changed = nullptr) {
    namespace fs = std::filesystem;
    const auto name = [](const std::string &key) { return fs::path(std::u8string(key.begin(), key.end())); };
    bool ok = true;
    unsigned tries = RR_SAVE_TRIES;
    for (const auto &entry : last) {
        if (!inside_folder(entry.first)) { ok = false; continue; }
        const fs::path target = folder / name(entry.first);
        std::vector<uint8_t> bytes;
        const RrSaveFound found = read_save(target, bytes, tries);
        if (found == RR_SAVE_HELD) { ok = false; continue; }
        const std::optional<std::vector<uint8_t>> now = found == RR_SAVE_READ ? std::optional(bytes) : std::nullopt;
        if (now == entry.second) continue;
        const fs::path kept = backup / name(entry.first);
        if (now && !write_temporary(kept, *now)) { ok = false; continue; }
        std::error_code ec;
        const bool written = entry.second ? replace_file(target, *entry.second) : fs::remove(target, ec);
        ok = written && ok;
        if (changed && written) *changed = true;
        if (!now) continue;
        if (!written) fs::remove(temporary_of(kept), ec);
        else {
            fs::rename(temporary_of(kept), kept, ec);
            if (ec) std::fprintf(stderr, "The save before this match could not take its place in the backup folder: it is kept beside it as .tmp.\n");
        }
    }
    return ok;
}

}  // namespace rr_amiga_savefile
