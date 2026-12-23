/* What of the picture a player is shown. The machine's picture (cd32_machine.h) is wide enough for the console's own screen, which begins further
 * left than a game's: shown whole, a game sits right of the middle. This follows the display window the program opens (DIWSTRT, DIWSTOP) and
 * puts it in the middle, with no less around it than a standard screen. The machine and its picture do not change. Original Retro-Recomp code, MIT. */
#ifndef RR_CD32_VIEW_H
#define RR_CD32_VIEW_H
#include <algorithm>
#include <cstdint>

namespace rr_cd32 {

struct Rect {
    int x, y, w, h;                                             /* hires pixels, lines */
    bool operator==(const Rect &) const = default;
};

class View {
public:
    static constexpr int WIDTH = 640, LINES_PAL = 256, LINES_NTSC = 200;       /* a standard screen */

    View(int width, int lines, bool ntsc) : width(width), lines(lines), least(ntsc ? LINES_NTSC : LINES_PAL),
        now{(width - WIDTH) / 2, (lines - least) / 2, WIDTH, least} {}

    /* The program's window at this frame, its edges in the picture; one that ends before it begins is open to the picture's edge. */
    void window(int left, int top, int right, int bottom) {
        if (right <= left) right = width;
        if (bottom <= top) bottom = lines;
        left = std::clamp(left, 0, width); right = std::clamp(right, 0, width);
        top = std::clamp(top, 0, lines); bottom = std::clamp(bottom, 0, lines);
        if (right - left < 128 || bottom - top < 32) return;    /* a sliver is no screen */
        next = around({left, top, right - left, bottom - top});
        waited = 0;
        waiting = !(next == now);
    }
    /* Once a frame. A program that goes from one window to another all the time must not shake the picture: a second change soon after one waits
     * until the window has held. */
    void frame() {
        since = std::min(since + 1, CALM);
        if (!waiting || (since < CALM && ++waited < HELD)) return;
        now = next;
        waiting = false;
        since = 0;
    }
    const Rect &shown() const { return now; }

private:
    static constexpr int CALM = 50, HELD = 25;
    int width, lines, least;
    Rect now, next{};
    bool waiting = false;
    int waited = 0, since = CALM;

    static void widen(int &at, int &size, int to, int room) {
        if (size < to) { at -= (to - size) / 2; size = to; }
        at = std::clamp(at, 0, room - size);
    }
    Rect around(Rect r) const {
        r.w += r.w & 1;                                         /* whole lores pixels */
        widen(r.x, r.w, std::min(WIDTH, width), width);
        widen(r.y, r.h, std::min(least, lines), lines);
        return r;
    }
};

}
#endif
