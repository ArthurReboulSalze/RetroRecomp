/* How long a frame of the machine lasts, for the clock of the window. A picture has 313 lines in PAL and 263 in NTSC, one less in a game that clears LOF, and one after the other when it is
 * interlaced: 49.92, 50.08 or 50.00 frames a second, or 59.83, 60.05 or 59.94. A program changes from one to the other as it likes, whatever the console was sold as (BEAMCON0): a click on
 * Defender of the Crown II's first picture takes the PAL console to 60 Hz. The sound of the frames tells which: a sixth less of it, at once, and half a line is a sample and a half, read over a second.
 * Paced at the wrong one, the game makes less sound than the player hears: the reserve runs out, again and again, for as long as it lasts (30 December 2026).
 * Original RetroRecomp code: MIT. */
#ifndef RR_CD32_BEAT_H
#define RR_CD32_BEAT_H
#include <algorithm>
#include <cmath>
#include <cstddef>

namespace rr_cd32 {

class Beat {
public:
    static constexpr unsigned FRAMES = 50;              /* the half lines are read again after so many: a second */
    Beat(bool ntsc, unsigned rate) : rate(rate) { take(ntsc); if (!ntsc) lines = most; }
    void frame(size_t samples) {
        const double lasted = (double)samples / rate;
        if (lasted < 0.014 || lasted > 0.024) return;   /* no whole frame: it says nothing */
        if ((lasted < 0.0183) != ntsc) take(!ntsc);
        heard += samples;
        if (++frames < FRAMES) return;
        lines = std::clamp(std::round(2.0 * (double)heard / (frames * rate * line)) / 2.0, most - 1.0, most);
        frames = 0;
        heard = 0;
    }
    double seconds() const { return lines * line; }

private:
    void take(bool sixty) {
        ntsc = sixty;
        most = ntsc ? 263 : 313;
        line = ntsc ? 227.5 * 8 / 28636360.0 : 227.0 * 8 / 28375160.0;
        lines = most - 0.5;                             /* until a second of it is known */
        frames = 0;
        heard = 0;
    }
    double most = 0, line = 0, lines = 0, rate;
    bool ntsc = false;
    unsigned frames = 0;
    size_t heard = 0;
};

}
#endif
