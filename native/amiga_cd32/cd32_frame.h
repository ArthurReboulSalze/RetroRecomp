/* What the two machines behind cd32_machine.h make of a frame in the same way, whatever chips drew it (cd32_machine.cpp on vAmiga's, cd32_chips.cpp
 * on ours): where the picture begins, an interlaced screen's two fields, the level of the disc beside Paula, and the numbers two runs are
 * compared by. Original Retro-Recomp code, MIT. */
#ifndef RR_CD32_FRAME_H
#define RR_CD32_FRAME_H
#include "cd32_machine.h"

#include <algorithm>
#include <cstring>
#include <fstream>
#include <stdexcept>

namespace rr_cd32 {

/* The board's time is in clocks of the 28 MHz crystal, 8 per colour clock, 227 colour clocks per line. */
constexpr int64_t CRYSTAL_PAL = 28375160, CRYSTAL_NTSC = 28636360, LINE_CLOCKS = 227 * 8;
/* The first line of the picture, and its first super-hires pixel after the beam's blanking. The console's screen starts at line 29, pixel 244. */
constexpr int FIRST_LINE_PAL = 28, FIRST_LINE_NTSC = 26, FIRST_TEXEL = 240;

/* What two of Paula's channels at their loudest give on one side in vAmiga (AudioPort: 128 * 64 * 0.000025 each). A disc at full scale is
 * given the same: the level between the two on a real console has not been measured. */
constexpr float PAULA_FULL = 0.4096f;

inline void to_samples(const std::vector<float> &mix, size_t count, std::vector<int16_t> &sound) {
    sound.resize(count * 2);
    for (size_t i = 0; i < count * 2; i++) sound[i] = (int16_t)std::clamp(mix[i] * 32767.0f, -32768.0f, 32767.0f);
}

/* The picture of a screen that may be interlaced. */
struct Fields {
    std::vector<uint32_t> picture, field, before;       /* what is shown; this frame's lines, and the last frame's while interlaced */
    int lines = 0;                                      /* of `picture` */
    bool before_long = false;

    void start(int height) { picture.assign((size_t)PICTURE_WIDTH * (size_t)(lines = height), 0xFF000000u); }
    /* `field` holds the frame's `height` lines. */
    void show(int height, bool interlaced, bool long_field) {
        if (!interlaced) {
            lines = height;
            picture = field;
            before.clear();
            return;
        }
        /* The long field's line y is row 2y, the short field's row 2y + 1; a field without its pair is shown on both. */
        const std::vector<uint32_t> &other = before.size() == field.size() && before_long != long_field ? before : field;
        lines = 2 * height;
        picture.resize((size_t)PICTURE_WIDTH * (size_t)lines);
        for (int row = 0; row < lines; row++) {
            const std::vector<uint32_t> &from = (row % 2 == 0) == long_field ? field : other;
            std::copy_n(from.data() + (size_t)(row / 2) * PICTURE_WIDTH, PICTURE_WIDTH, picture.data() + (size_t)row * PICTURE_WIDTH);
        }
        before.swap(field);
        before_long = long_field;
    }
};

inline void write_chip_ram(const std::string &path, const uint8_t *chip, uint32_t size) {
    std::ofstream out(path, std::ios::binary);
    const char head[8] = {0, 0, 0, 0, (char)(size >> 24), (char)(size >> 16), (char)(size >> 8), (char)size};
    out.write(head, sizeof head);
    out.write((const char *)chip, size);
    if (!out.flush()) throw std::runtime_error("cannot write " + path);
}

/* FNV-1a over 8 bytes at a time: a whole memory for every frame. */
inline uint64_t wide_hash(const void *data, size_t size, uint64_t h = 14695981039346656037ull) {
    const uint8_t *p = (const uint8_t *)data;
    for (; size >= 8; size -= 8, p += 8) { uint64_t v; std::memcpy(&v, p, 8); h = (h ^ v) * 1099511628211ull; h ^= h >> 29; }
    while (size--) h = (h ^ *p++) * 1099511628211ull;
    return h;
}

/* `registers`: D0 to D7, A0 to A7, the address of the instruction and SR. */
inline Machine::Hashes frame_hashes(const uint32_t (&registers)[18], int64_t clock, const std::vector<uint8_t> &saves, const uint8_t *chip, size_t chip_size,
                                    const std::vector<uint32_t> &picture, const std::vector<int16_t> &sound) {
    return {wide_hash(saves.data(), saves.size(), wide_hash(&clock, sizeof clock, wide_hash(registers, sizeof registers))), wide_hash(chip, chip_size),
            wide_hash(picture.data(), picture.size() * sizeof(uint32_t)), wide_hash(sound.data(), sound.size() * sizeof(int16_t))};
}

}
#endif
