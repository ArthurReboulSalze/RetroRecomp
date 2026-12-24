/* How a file an Amiga install saves reaches the player's disk. Original Retro-Recomp code, MIT.
 *
 * Header-only and free of the machine, so a small authored program can check it (tests/test_amiga_resload.py):
 *  - a name the game gives is written below the game's save folder only; a name that is absolute, names a volume or a drive
 *    (a colon), uses a backslash, or has an empty, "." or ".." part is refused, never written elsewhere;
 *  - the bytes go to `<name>.tmp` first and replace the file only once every byte reached the disk, flushed and closed: a disk
 *    that refuses the write (or the close) leaves the earlier file as it was and no half-written one;
 *  - at the clean end of a multiplayer match the host writes the match's saves back once (commit_folder): only the files that
 *    changed, each one's previous bytes first kept at the same name in a backup folder beside the save folder. */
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

/* Replaces `target` with `data` through `<target>.tmp`. False (and no temporary left) when anything refused. */
inline bool replace_file(const std::filesystem::path &target, const std::vector<uint8_t> &data) {
    namespace fs = std::filesystem;
    std::error_code ec;
    fs::create_directories(target.parent_path(), ec);
    fs::path temporary = target;
    temporary += ".tmp";
    bool ok;
    {
        std::ofstream out(temporary, std::ios::binary | std::ios::trunc);
        out.write(reinterpret_cast<const char *>(data.data()), static_cast<std::streamsize>(data.size()));
        out.flush();
        ok = out.good();
        out.close();
        ok = ok && !out.fail();
    }
    if (ok) {
        fs::rename(temporary, target, ec);
        ok = !ec;
    }
    if (!ok) fs::remove(temporary, ec);
    return ok;
}

/* The bytes of `file`: no file, read whole, or held by another program (native/save_read.h; `tries` is shared by the files of one start). */
inline RrSaveFound read_save(const std::filesystem::path &file, std::vector<uint8_t> &bytes, unsigned &tries) {
    const RrSaveOpen open = [](const void *path) {
#ifdef _WIN32
        return _wfopen(static_cast<const std::filesystem::path *>(path)->c_str(), L"rb");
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
 * they say nothing of what the file holds, and nothing may be written over it). All the held ones share the two seconds of one. */
template <typename Take> inline void read_folder(const std::filesystem::path &folder, Take take) {
    namespace fs = std::filesystem;
    std::error_code ec;
    if (!fs::is_directory(folder, ec)) return;
    unsigned tries = RR_SAVE_TRIES;
    for (auto &e : fs::recursive_directory_iterator(folder, ec)) {
        if (!e.is_regular_file(ec) || e.path().extension() == ".tmp") continue;
        std::vector<uint8_t> bytes;
        const RrSaveFound found = read_save(e.path(), bytes, tries);
        if (found != RR_SAVE_NONE) take(e.path(), std::move(bytes), found == RR_SAVE_HELD);
    }
}

/* The host's saves at the clean end of a match (RrhkMachine.session_save_commit): `last` holds each name the match saved (key as
 * inside_folder takes it) with its final bytes, or nothing for a file the game removed. A name whose file below `folder` already
 * holds those bytes (or, removed, has no file) is left alone. Otherwise the file there now is first kept below `backup` at the same
 * name (replace_file, so a one-step backup: the backup of the match before goes), then the new bytes replace it (replace_file) or it
 * is removed. A file that another program holds (all of them share the two seconds of one), or whose backup could not be written, stays as it was. True when every change reached the
 * disk. */
inline bool commit_folder(const std::filesystem::path &folder, const std::filesystem::path &backup,
                          const std::map<std::string, std::optional<std::vector<uint8_t>>> &last) {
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
        if (now && !replace_file(backup / name(entry.first), *now)) { ok = false; continue; }
        if (entry.second) ok = replace_file(target, *entry.second) && ok;
        else {
            std::error_code ec;
            ok = fs::remove(target, ec) && ok;
        }
    }
    return ok;
}

}  // namespace rr_amiga_savefile
