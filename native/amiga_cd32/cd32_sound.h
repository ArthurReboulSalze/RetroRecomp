/* The sound of the CD32's or the CDTV's drive, on its way to the player: the 44,100 samples a second of the disc, played on the console's own clock, and
 * given at the rate of the Amiga's sound (48,000). Original Retro-Recomp code, MIT. */
#ifndef RR_CD32_SOUND_H
#define RR_CD32_SOUND_H
#include <array>
#include <cstddef>
#include <cstdint>

namespace rr_cd32 {

class CdSound {
public:
    static constexpr int IN_RATE = 44100, OUT_RATE = 48000, SECTOR = 588;   /* stereo samples */
    static constexpr int FULL = 1024;                   /* the converter's loudest */
    explicit CdSound(int64_t clock_hz) : second(clock_hz) {}

    /* The drive's side. `now` never goes back. */
    void load(const uint8_t *raw);                      /* the sector under the head: 2,352 bytes, played after what is left of the last one */
    void run(int64_t now, bool paused, int volume);     /* the converter's output up to `now`, 0 to FULL; muted, the disc still goes by */
    void stop() { held = first = 0; last = {}; }

    /* The player's side: adds `count` stereo samples to `mix`, a full-scale disc reaching `level`. */
    void render(float *mix, size_t count, float level);

private:
    struct Pair { int16_t left, right; };
    static constexpr int QUEUE = 4 * SECTOR, RING = 4096, HALF = 32, UP = 160, DOWN = 147;     /* 44,100 / 48,000 = 147 / 160 */
    /* A sector comes up to a line late: this much silence goes before the first, so that the next is always there in time. */
    static constexpr int CUSHION = 8;
    /* How far behind the converter the player's side reads, in samples: the filter's half and the unevenness of a frame's end. */
    static constexpr int DELAY = HALF + 32;

    int64_t second;
    std::array<Pair, QUEUE> queue{};                    /* sectors read, not played yet */
    int first = 0, held = 0;
    Pair last{};
    std::array<Pair, RING> ring{};                      /* what the converter has given, by its count of samples */
    int64_t written = 0, at = -1;                       /* at: the sample the next one of the player's stands on, -1 before the first */
    int phase = 0;
};

}
#endif
