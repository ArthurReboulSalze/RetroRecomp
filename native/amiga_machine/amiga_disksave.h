/* What a game writes on its floppy disk, kept beside the game: never in the player's own disk image. Original Retro-Recomp code, MIT.
 *
 * Header-only and free of the machine, so a small authored program can check it (tests/test_amiga_floppy.py). The file belongs to the
 * disk's sectors and holds the tracks that differ from them: an AmigaDOS track as its 11 sectors, so nothing in it depends on how vAmiga
 * lays a track out, and a track the game formats its own way as the drive holds it (MFM). Every number is little-endian:
 *   "RRAMIGA-DISK-2\0\0" | the digest of the original disk's sectors, 8 bytes | the number of tracks, 4 bytes
 *   | per track: its number, 4 bytes; 0 for sectors or 1 for MFM, 4 bytes; its size, 4 bytes; its bytes
 *   | FNV-1a 64 of everything before, 8 bytes
 * A file that is cut, longer, changed or made for another disk is refused whole. */
#pragma once
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <string>
#include <system_error>
#include <vector>
#include "amiga_savefile.h"

namespace rr_amiga_disksave {

using Tracks = std::map<uint32_t, std::vector<uint8_t>>;      // MFM, as the drive holds them
struct Saved {
    bool mfm = false;
    std::vector<uint8_t> bytes;
    bool operator==(const Saved &other) const { return mfm == other.mfm && bytes == other.bytes; }
};
using File = std::map<uint32_t, Saved>;

static constexpr char MAGIC[16] = "RRAMIGA-DISK-2";
static constexpr uint32_t MAX_TRACKS = 168, MAX_TRACK_BYTES = 32768;
static constexpr uint32_t SECTORS = 11, SECTOR_BYTES = 512, SECTORS_BYTES = SECTORS * SECTOR_BYTES;

inline uint64_t digest(const uint8_t *p, size_t n, uint64_t h = 14695981039346656037ull) {
    for (size_t i = 0; i < n; i++) { h ^= p[i]; h *= 1099511628211ull; }
    return h;
}
inline void put(std::vector<uint8_t> &out, uint64_t v, int bytes) { for (int b = 0; b < bytes; b++) out.push_back((uint8_t)(v >> (8 * b))); }
inline uint64_t get(const uint8_t *p, int bytes) { uint64_t v = 0; for (int b = 0; b < bytes; b++) v |= (uint64_t)p[b] << (8 * b); return v; }

/* The 11 sectors of an AmigaDOS track, wherever on the track each one starts. False when the track is anything else, or says more than its
 * sectors do (a label, a second copy of a sector, a sync mark with no good sector behind it): such a track is kept as MFM. */
inline bool sectors_of(const std::vector<uint8_t> &mfm, uint32_t track, std::vector<uint8_t> &out) {
    const size_t size = mfm.size();
    static constexpr size_t LENGTH = 4 + 8 + 32 + 8 + 8 + 2 * SECTOR_BYTES;       // from the sync mark on
    if (size < SECTORS * LENGTH) return false;
    const auto at = [&](size_t p) { return mfm[p % size]; };
    // `n` bytes from `p`, the odd bits of all of them first; and the sum of their data bits by longs, as the checksums take it.
    const auto decoded = [&](size_t p, size_t k, size_t n) { return (uint8_t)((at(p + k) & 0x55) << 1 | (at(p + n + k) & 0x55)); };
    const auto summed = [&](size_t p, size_t n, size_t check) {
        for (size_t b = 0; b < 4; b++) {
            uint8_t sum = 0;
            for (size_t k = b; k < n; k += 4) sum ^= at(p + k) & 0x55;
            if (sum != decoded(check, b, 4)) return false;
        }
        return true;
    };
    std::vector<uint8_t> found(SECTORS_BYTES);
    uint32_t seen = 0;
    for (size_t p = 0; p < size; p++) {
        if (at(p) != 0x44 || at(p + 1) != 0x89) continue;
        if (at(p + size - 2) == 0x44 && at(p + size - 1) == 0x89) continue;       // the second word of a mark
        if (at(p + 2) != 0x44 || at(p + 3) != 0x89) return false;
        const size_t info = p + 4, label = info + 8, header_sum = label + 32, data_sum = header_sum + 8, data = data_sum + 8;
        const uint8_t sector = decoded(info, 2, 4);
        if (decoded(info, 0, 4) != 0xFF || decoded(info, 1, 4) != track || sector >= SECTORS || seen >> sector & 1) return false;
        for (size_t k = 0; k < 32; k++) if (at(label + k) & 0x55) return false;
        if (!summed(info, 40, header_sum) || !summed(data, 2 * SECTOR_BYTES, data_sum)) return false;
        for (size_t k = 0; k < SECTOR_BYTES; k++) found[sector * SECTOR_BYTES + k] = decoded(data, k, SECTOR_BYTES);
        seen |= 1u << sector;
    }
    if (seen != (1u << SECTORS) - 1) return false;
    out = std::move(found);
    return true;
}

/* The sectors that differ between two states of a disk's changed tracks, over its `original` ones; -1 when one of the tracks that differ is
 * not AmigaDOS's (a disk being formatted, a track half written). */
inline int sectors_written(const std::vector<std::vector<uint8_t>> &original, const Tracks &before, const Tracks &after) {
    int count = 0;
    for (uint32_t t = 0; t < original.size(); t++) {
        const auto was = before.find(t), is = after.find(t);
        const auto &old = was == before.end() ? original[t] : was->second, &now = is == after.end() ? original[t] : is->second;
        if (old == now) continue;
        std::vector<uint8_t> a, b;
        if (!sectors_of(old, t, a) || !sectors_of(now, t, b)) return -1;
        for (size_t at = 0; at < SECTORS_BYTES; at += SECTOR_BYTES) count += std::memcmp(a.data() + at, b.data() + at, SECTOR_BYTES) != 0;
    }
    return count;
}

inline std::vector<uint8_t> pack(uint64_t original, const File &tracks) {
    std::vector<uint8_t> out(MAGIC, MAGIC + sizeof MAGIC);
    put(out, original, 8);
    put(out, tracks.size(), 4);
    for (const auto &t : tracks) {
        put(out, t.first, 4);
        put(out, t.second.mfm, 4);
        put(out, t.second.bytes.size(), 4);
        out.insert(out.end(), t.second.bytes.begin(), t.second.bytes.end());
    }
    put(out, digest(out.data(), out.size()), 8);
    return out;
}

/* False, and `tracks` untouched, for anything but a whole file made for the disk `original`. */
inline bool unpack(const std::vector<uint8_t> &in, uint64_t original, File &tracks) {
    const size_t head = sizeof MAGIC + 12;
    if (in.size() < head + 8 || std::memcmp(in.data(), MAGIC, sizeof MAGIC)) return false;
    const size_t end = in.size() - 8;
    if (get(in.data() + end, 8) != digest(in.data(), end) || get(in.data() + sizeof MAGIC, 8) != original) return false;
    const uint32_t count = (uint32_t)get(in.data() + sizeof MAGIC + 8, 4);
    if (count > MAX_TRACKS) return false;
    File found;
    size_t at = head;
    for (uint32_t n = 0; n < count; n++) {
        if (end - at < 12) return false;
        const uint32_t track = (uint32_t)get(in.data() + at, 4), kind = (uint32_t)get(in.data() + at + 4, 4), size = (uint32_t)get(in.data() + at + 8, 4);
        at += 12;
        if (track >= MAX_TRACKS || kind > 1 || size > end - at || found.count(track)) return false;
        if (kind ? !size || size > MAX_TRACK_BYTES : size != SECTORS_BYTES) return false;
        found[track] = {kind == 1, {in.begin() + (ptrdiff_t)at, in.begin() + (ptrdiff_t)(at + size)}};
        at += size;
    }
    if (at != end) return false;
    tracks = std::move(found);
    return true;
}

/* What stands at a disk's save file when the game starts. */
enum class Start {
    NONE,        // no file: the game never saved on this disk
    READ,        // the saved tracks are in `tracks`
    ASIDE,       // a damaged file, or another disk's: renamed `.damaged` (`.damaged2`... when there is one already), the original disk plays
    HELD         // a file that is there and cannot be read, or not set aside (another program has it open): nothing may be saved over it
};

/* A backup, a synchronisation or an antivirus keeps a file for a moment: it is tried again, a tenth of a second apart, `tries` being shared by the disks
 * of one start (rr_save_again). */
inline Start start_from(const std::filesystem::path &file, uint64_t original, File &tracks, unsigned &tries) {
    namespace fs = std::filesystem;
    do {
        unsigned once = 1;
        std::error_code ec;
        std::vector<uint8_t> bytes;
        const RrSaveFound found = rr_amiga_savefile::read_save(file, bytes, once);
        if (found == RR_SAVE_NONE) return Start::NONE;
        if (found == RR_SAVE_HELD) continue;
        if (unpack(bytes, original, tracks)) return Start::READ;
        for (unsigned copy = 1; copy < 100; copy++) {
            fs::path aside = file;
            aside += copy == 1 ? std::string(".damaged") : ".damaged" + std::to_string(copy);
            if (fs::exists(aside, ec) || ec) continue;
            fs::rename(file, aside, ec);
            if (!ec) return Start::ASIDE;
            break;
        }
    } while (rr_save_again(&tries));
    return Start::HELD;
}

/* The save file of one disk during a run. */
struct Slot {
    bool held = false;           // HELD at the start: this run plays from the original disk, so its saves would lose what the file holds
    bool unsaved = false;        // the last write was refused: to be tried again, even once the disk is out of the drive
    uint64_t written = 0;        // the digest of the file written last
    unsigned refused = 0;        // the times the player is to be told: one for a file held at the start, one more for each save since

    Start start(const std::filesystem::path &file, uint64_t original, File &tracks, unsigned &tries) {
        const Start found = start_from(file, original, tracks, tries);
        held = found == Start::HELD;
        refused = held;
        return found;
    }
    /* False when the write is to be tried again. A held file is never written, whatever became of it since. */
    bool write(const std::filesystem::path &file, uint64_t original, const File &tracks) {
        if (held) { refused++; return true; }
        const std::vector<uint8_t> bytes = pack(original, tracks);
        unsaved = !rr_amiga_savefile::replace_file(file, bytes);
        if (!unsaved) written = rr_amiga_savefile::digest_of(bytes);
        return !unsaved;
    }
    /* Asked every five seconds of the game: true once when writes have been refused from one time to the next, for the player to be told. What a scan of
     * the file holds up for a moment says nothing. */
    bool late() {
        const bool tell = unsaved && waits && !told;
        waits = unsaved;
        told = unsaved && (told || tell);
        return tell;
    }

private:
    bool waits = false, told = false;
};

}  // namespace rr_amiga_disksave
