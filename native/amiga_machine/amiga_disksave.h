/* What a game writes on its floppy disk, kept beside the game: never in the player's own disk image. Original Retro-Recomp code, MIT.
 *
 * Header-only and free of the machine, so a small authored program can check it (tests/test_amiga_floppy.py). The file holds the tracks
 * that differ from the disk the game was converted from, as the drive holds them (MFM), so a disk the game formats its own way is kept as
 * it is too. Every number is little-endian:
 *   "RRAMIGA-DISK-1\0\0" | the digest of the original disk's tracks, 8 bytes | the number of tracks, 4 bytes
 *   | per track: its number, 4 bytes; its size, 4 bytes; its bytes | FNV-1a 64 of everything before, 8 bytes
 * A file that is cut, longer, changed or made for another disk is refused whole. */
#pragma once
#include <cstdint>
#include <cstring>
#include <map>
#include <vector>

namespace rr_amiga_disksave {

using Tracks = std::map<uint32_t, std::vector<uint8_t>>;

static constexpr char MAGIC[16] = "RRAMIGA-DISK-1";
static constexpr uint32_t MAX_TRACKS = 168, MAX_TRACK_BYTES = 32768;

inline uint64_t digest(const uint8_t *p, size_t n, uint64_t h = 14695981039346656037ull) {
    for (size_t i = 0; i < n; i++) { h ^= p[i]; h *= 1099511628211ull; }
    return h;
}
inline void put(std::vector<uint8_t> &out, uint64_t v, int bytes) { for (int b = 0; b < bytes; b++) out.push_back((uint8_t)(v >> (8 * b))); }
inline uint64_t get(const uint8_t *p, int bytes) { uint64_t v = 0; for (int b = 0; b < bytes; b++) v |= (uint64_t)p[b] << (8 * b); return v; }

inline std::vector<uint8_t> pack(uint64_t original, const Tracks &tracks) {
    std::vector<uint8_t> out(MAGIC, MAGIC + sizeof MAGIC);
    put(out, original, 8);
    put(out, tracks.size(), 4);
    for (const auto &t : tracks) {
        put(out, t.first, 4);
        put(out, t.second.size(), 4);
        out.insert(out.end(), t.second.begin(), t.second.end());
    }
    put(out, digest(out.data(), out.size()), 8);
    return out;
}

/* False, and `tracks` untouched, for anything but a whole file made for the disk `original`. */
inline bool unpack(const std::vector<uint8_t> &in, uint64_t original, Tracks &tracks) {
    const size_t head = sizeof MAGIC + 12;
    if (in.size() < head + 8 || std::memcmp(in.data(), MAGIC, sizeof MAGIC)) return false;
    const size_t end = in.size() - 8;
    if (get(in.data() + end, 8) != digest(in.data(), end) || get(in.data() + sizeof MAGIC, 8) != original) return false;
    const uint32_t count = (uint32_t)get(in.data() + sizeof MAGIC + 8, 4);
    if (count > MAX_TRACKS) return false;
    Tracks found;
    size_t at = head;
    for (uint32_t n = 0; n < count; n++) {
        if (end - at < 8) return false;
        const uint32_t track = (uint32_t)get(in.data() + at, 4), size = (uint32_t)get(in.data() + at + 4, 4);
        at += 8;
        if (track >= MAX_TRACKS || size > MAX_TRACK_BYTES || size > end - at || found.count(track)) return false;
        found[track].assign(in.begin() + (ptrdiff_t)at, in.begin() + (ptrdiff_t)(at + size));
        at += size;
    }
    if (at != end) return false;
    tracks = std::move(found);
    return true;
}

}  // namespace rr_amiga_disksave
