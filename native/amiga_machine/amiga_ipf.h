#pragma once
// An IPF image (SPS/CAPS) as the tracks a drive reads: the MFM cells of each track from the index on, and where a Copylock's cells are
// shorter or longer (MIT). amiga_ipf.py reads the same file for the conversion and refuses what is not played (weak bits, other timings).
//
// The file describes a track block by block: elements (sync cells as they are; data and gap bytes, encoded here with their clock bits),
// then the gap to the next block, and the bit after the index where block 0 starts. The CAPS library is not used.
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <map>
#include <utility>
#include <vector>

namespace rr_amiga_ipf {

struct Zone { uint32_t from, to; double delay; };                 // cells [from, to) after the index last `delay` times the usual
struct Track { std::vector<uint8_t> cells; std::vector<Zone> zones; };       // whole bytes of cells; none: an unformatted track

static constexpr uint32_t NOISE = 1, AUTO = 2, COPYLOCK = 3;
static constexpr uint32_t MOST_CELLS = 30000 * 8;                 // a track of the drive holds 32,768 bytes

inline bool is_ipf(const uint8_t *data, size_t size) { return size > 12 && !std::memcmp(data, "CAPS", 4); }

class Reader {
    struct Entry { uint32_t density, start, bits, blocks; const uint8_t *data; size_t size; bool weak; };
    std::vector<bool> out;                                         // the cells from block 0's start
    size_t exact = 0;                                              // their number as the file says it
    bool last = false;                                             // the last data bit: the next clock bit depends on it

    static uint32_t be(const uint8_t *p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]; }
    void bit(bool value) { out.push_back(!last && !value); out.push_back(value); last = value; }
    void raw(uint32_t value, size_t cells) {
        for (size_t n = cells; n-- > 0;) out.push_back(value >> n & 1);
        if (cells) last = value & 1;
    }

    bool block(const Entry &entry, uint32_t index, bool in_bits) {
        const uint8_t *head = entry.data + 32 * index;
        const uint32_t data_cells = be(head), gap_cells = be(head + 4), flags = be(head + 20), gap = be(head + 24);
        size_t at = be(head + 28);
        const size_t begin = out.size();
        if (data_cells > MOST_CELLS || gap_cells > MOST_CELLS) return false;
        while (at) {
            if (at >= entry.size) return false;
            const uint8_t what = entry.data[at++];
            if (!what) break;
            const unsigned width = what >> 5, kind = what & 31;
            size_t count = 0;
            if (width > 4 || entry.size - at < width) return false;
            for (unsigned n = 0; n < width; n++) count = count << 8 | entry.data[at++];
            const size_t bits = in_bits && (flags & 4) ? count : count * 8, bytes = (bits + 7) / 8;
            if (count > MOST_CELLS || bytes > entry.size - at || out.size() - begin + bits > MOST_CELLS) return false;
            if (kind == 1 || kind == 4) {
                for (size_t n = 0; n < bits; n++) raw(entry.data[at + n / 8] >> (7 - n % 8) & 1, 1);
            } else if (kind == 2 || kind == 3) {
                for (size_t n = 0; n < bits; n++) bit(entry.data[at + n / 8] >> (7 - n % 8) & 1);
            } else {
                return false;                                      // weak bits: amiga_ipf.py refuses them
            }
            at += bytes;
        }
        if (out.size() - begin != data_cells) return false;
        // The machine hands the CPU the bytes of the track as they lie, where the chip counts them from the last sync mark: each block starts
        // on a whole byte, its gap made longer or shorter by four cells at most (the measured gaps are of any length).
        size_t gap_end = out.size() + gap_cells;
        exact += data_cells + gap_cells;
        if (gap_cells >= 16) gap_end = std::max(out.size(), (exact + 4) / 8 * 8);
        while (out.size() + 2 <= gap_end) bit(gap >> (7 - (gap_end - out.size()) / 2 % 8) & 1);
        if (out.size() < gap_end) raw(0, 1);
        return true;
    }

    bool track(const Entry &entry, bool in_bits, Track &result) {
        out.clear();
        exact = 0;
        last = false;
        if (entry.size < (size_t)entry.blocks * 32 || entry.blocks > 1000 || entry.weak) return false;
        std::vector<std::pair<uint32_t, uint32_t>> ends;           // each block: where its data ends, where its gap ends
        for (uint32_t n = 0; n < entry.blocks; n++) {
            const size_t begin = out.size();
            if (!block(entry, n, in_bits) || out.size() > MOST_CELLS) return false;
            ends.push_back({(uint32_t)begin + be(entry.data + 32 * n), (uint32_t)out.size()});
        }
        if (out.empty() || exact != entry.bits) return false;
        // The drive turns by whole bytes: the few cells over are taken from the gap that closes the track, where no loader reads.
        const uint32_t over = (uint32_t)(out.size() % 8);
        if (out.size() - ends.back().first < over) return false;
        out.resize(out.size() - over);
        const uint32_t cells = (uint32_t)out.size(), start = entry.start / 8 * 8 % cells;
        result.cells.assign(cells / 8, 0);
        for (uint32_t n = 0, to = start; n < cells; n++, to = to + 1 == cells ? 0 : to + 1)
            if (out[n]) result.cells[to / 8] |= (uint8_t)(0x80 >> (to % 8));
        if (entry.density == COPYLOCK) {
            // The fifth sector of a Copylock is written 5 % faster, the seventh 5 % slower, each from the end of the sector before it.
            if (ends.size() != 11) return false;
            for (const auto &[sector, delay] : {std::pair<size_t, double>{4, 0.95}, {6, 1.05}}) {
                const uint32_t from = (ends[sector - 1].first + start) % cells, to = (ends[sector].first + start) % cells;
                if (from < to) result.zones.push_back({from, to, delay});
                else { result.zones.push_back({from, cells, delay}); result.zones.push_back({0, to, delay}); }
            }
        }
        return true;
    }

public:
    // The disk's tracks by number (cylinder * 2 + head); false when the file is damaged or holds what is not played.
    bool read(const uint8_t *data, size_t size, std::map<uint32_t, Track> &tracks) {
        std::map<uint32_t, std::pair<uint32_t, Entry>> entries;    // by the file's key: the track, what describes it
        bool in_bits = false, info = false;
        if (!is_ipf(data, size)) return false;
        for (size_t at = 0; at < size;) {
            if (size - at < 12) return false;
            const uint8_t *record = data + at;
            const size_t length = be(record + 4);
            if (length < 12 || length > size - at) return false;
            at += length;
            const uint8_t *f = record + 12;
            if (!std::memcmp(record, "INFO", 4) && length >= 96) {
                info = true;
                in_bits = be(f + 4) == 2;
            } else if (!std::memcmp(record, "IMGE", 4) && length >= 80) {
                const uint32_t number = be(f) * 2 + be(f + 4);
                if (be(f) > 83 || be(f + 4) > 1) { if (be(f + 8) == NOISE || !be(f + 40)) continue; return false; }
                entries[be(f + 52)] = {number, Entry{be(f + 8), be(f + 20) * 8 + be(f + 24), be(f + 36), be(f + 40), nullptr, 0, (be(f + 48) & 1) != 0}};
            } else if (!std::memcmp(record, "DATA", 4) && length >= 28) {
                const size_t extra = be(f);
                if (extra > size - at) return false;
                auto found = entries.find(be(f + 12));
                if (found != entries.end()) { found->second.second.data = data + at; found->second.second.size = extra; }
                at += extra;
            }
        }
        if (!info) return false;
        for (const auto &[key, value] : entries) {
            const auto &[number, entry] = value;
            if (entry.density == NOISE || !entry.blocks) continue;
            if (tracks.count(number) || !entry.data || (entry.density != AUTO && entry.density != COPYLOCK)) return false;
            if (!track(entry, in_bits, tracks[number])) return false;
        }
        return !tracks.empty();
    }
};

}  // namespace rr_amiga_ipf
