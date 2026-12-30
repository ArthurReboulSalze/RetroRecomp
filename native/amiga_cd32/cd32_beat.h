/* How long a frame of the machine lasts, for the clock of the window. A picture has 313 lines in PAL (263 in NTSC), one less in a game that clears LOF, and one after the other when it is
 * interlaced: 49.92, 50.08 or 50.00 frames a second. The sound of the frames tells which, half a line being a sample and a half. Paced at 49.92, a game of 312 lines makes 0.3 % less sound
 * than the player hears: the reserve stays under half of what the kit wants, and a busy PC cuts the sound again and again (Defender of the Crown II, 30 December 2026).
 * Original RetroRecomp code: MIT. */
#ifndef RR_CD32_BEAT_H
#define RR_CD32_BEAT_H
#include <algorithm>
#include <cmath>
#include <cstddef>

namespace rr_cd32 {

class Beat {
public:
    static constexpr unsigned FRAMES = 50;              /* read again after so many: a second */
    Beat(bool ntsc, unsigned rate) : most(ntsc ? 263 : 313), line(ntsc ? 227.5 * 8 / 28636360.0 : 227.0 * 8 / 28375160.0), rate(rate), lines(ntsc ? 262.5 : 313) {}
    void frame(size_t samples) {
        heard += samples;
        if (++frames < FRAMES) return;
        lines = std::clamp(std::round(2.0 * (double)heard / (frames * (double)rate * line)) / 2.0, most - 1.0, most);
        frames = 0;
        heard = 0;
    }
    double seconds() const { return lines * line; }

private:
    double most, line, rate, lines;
    unsigned frames = 0;
    size_t heard = 0;
};

}
#endif
