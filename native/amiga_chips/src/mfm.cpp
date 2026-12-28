// A disk image as the tracks a drive's head sees (MIT). From AmigaDOS's published track format: 11 sectors, each with its header and its
// data split in odd and even bits, and a gap.
#include "rr_amiga_chipset.h"

#include <algorithm>
#include <cstddef>

namespace {

constexpr uint32_t SECTORS = 11, SECTOR = 512, SECTOR_MFM = 1088, HEADER_LONGS = 10, DATA_LONGS = 256;
constexpr uint32_t DATA_BITS = 0x55555555;

uint32_t long_at(const uint8_t *from) { return uint32_t{from[0]} << 24 | uint32_t{from[1]} << 16 | uint32_t{from[2]} << 8 | from[3]; }

// Writes long words of data bits, and sets the clock bits between them: 1 where both neighbours are 0.
struct Writer {
    uint8_t *to;
    uint32_t sum = 0;       // the checksum of the data bits written since it was last taken
    void raw(uint32_t value) {
        for (int shift = 24; shift >= 0; shift -= 8) *to++ = static_cast<uint8_t>(value >> shift);
    }
    void data(uint32_t bits) {
        bits &= DATA_BITS;
        sum ^= bits;
        const uint32_t before = to[-1] & 1;
        raw(bits | (~(bits << 1 | bits >> 1 | before << 31) & ~DATA_BITS));
    }
    void split(uint32_t value) { data(value >> 1), data(value); }
};

void encode_track(uint8_t *track, const uint8_t *sectors, uint32_t number) {
    std::fill_n(track, RR_TRACK_BYTES, uint8_t{0xaa});
    for (uint32_t n = 0; n < SECTORS; n++) {
        const uint8_t *const from = sectors + n * SECTOR;
        uint8_t *const first = track + n * SECTOR_MFM;
        // The bit before a track's first byte is the gap's last.
        if (n && (first[-1] & 1)) first[0] = 0x2a;
        Writer header{first + 4};
        header.raw(0x44894489);
        header.split(0xff000000 | number << 16 | n << 8 | (SECTORS - n));
        for (int label = 0; label < 8; label++) header.data(0);
        Writer data{first + 8 + 4 * (HEADER_LONGS + 4)};
        // The checksums come before the data, whose first clock bit needs the byte before: the data checksum's last bit.
        uint32_t sum = 0;
        for (uint32_t at = 0; at < SECTOR; at += 4) sum ^= long_at(from + at) ^ long_at(from + at) >> 1;
        header.split(header.sum), header.split(sum & DATA_BITS);
        for (uint32_t at = 0; at < SECTOR; at += 4) data.data(long_at(from + at) >> 1);
        for (uint32_t at = 0; at < SECTOR; at += 4) data.data(long_at(from + at));
    }
    uint8_t *const gap = track + SECTORS * SECTOR_MFM;
    if (gap[-1] & 1) gap[0] = 0x2a;
}

}  // namespace

extern "C" int32_t rr_disk_from_adf(RrDisk *disk, const uint8_t *image, size_t size) {
    if (size % (SECTORS * SECTOR) || size / (SECTORS * SECTOR) > RR_DISK_TRACKS) return 0;
    const uint32_t formatted = static_cast<uint32_t>(size / (SECTORS * SECTOR));
    uint32_t noise = 0x2f6e2b1;
    for (uint32_t n = 0; n < RR_DISK_TRACKS; n++) {
        disk->length[n] = RR_TRACK_BYTES;
        if (n < formatted) {
            encode_track(disk->track[n], image + n * SECTORS * SECTOR, n);
            continue;
        }
        // A track nobody formatted: noise, the same each time.
        for (uint32_t at = 0; at < RR_TRACK_BYTES; at++) noise = noise * 1103515245 + 12345, disk->track[n][at] = static_cast<uint8_t>(noise >> 16);
    }
    return 1;
}
