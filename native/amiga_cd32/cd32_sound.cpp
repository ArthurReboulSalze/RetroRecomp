// The sound of the CD32's drive (see cd32_sound.h). Original Retro-Recomp code, MIT.
#include "cd32_sound.h"

#include <algorithm>
#include <cmath>
#include <vector>

namespace rr_cd32 {

void CdSound::load(const uint8_t *raw) {
    auto put = [&](Pair pair) {
        if (held == QUEUE) { first = (first + 1) % QUEUE; held--; }
        queue[(size_t)((first + held++) % QUEUE)] = pair;
    };
    if (!held) for (int i = 0; i < CUSHION; i++) put(last);
    for (int i = 0; i < SECTOR; i++, raw += 4) put({(int16_t)(raw[0] | raw[1] << 8), (int16_t)(raw[2] | raw[3] << 8)});
}

void CdSound::run(int64_t now, bool paused, int volume) {
    const int64_t end = now / second * IN_RATE + now % second * IN_RATE / second;
    if (end - written > RING) written = end - RING;
    for (; written < end; written++) {
        Pair out{};
        if (held && !paused) {
            out = last = queue[(size_t)first];
            first = (first + 1) % QUEUE;
            if (!--held) last = {};
        }
        ring[(size_t)(written % RING)] = volume == FULL ? out : Pair{(int16_t)(out.left * volume / FULL), (int16_t)(out.right * volume / FULL)};
    }
}

/* The low-pass of the change of rate: a sinc cut at 22,050 Hz under a Kaiser window (beta 8), one row per place between two samples. */
static const std::vector<float> &filter(int half, int up) {
    static const std::vector<float> rows = [&] {
        auto bessel = [](double x) {
            double sum = 1, term = 1;
            for (int n = 1; n < 40; n++) { term *= x / (2 * n) * (x / (2 * n)); sum += term; }
            return sum;
        };
        std::vector<float> out;
        for (int row = 0; row < up; row++) {
            std::vector<double> taps;
            double sum = 0;
            for (int k = 1 - half; k <= half; k++) {
                const double x = k - (double)row / up, pi = 3.14159265358979323846, edge = x / half;
                taps.push_back((x == 0 ? 1 : std::sin(pi * x) / (pi * x)) * bessel(8 * std::sqrt(std::max(0.0, 1 - edge * edge))));
                sum += taps.back();
            }
            for (double tap : taps) out.push_back((float)(tap / sum));
        }
        return out;
    }();
    return rows;
}

void CdSound::render(float *mix, size_t count, float level) {
    const std::vector<float> &taps = filter(HALF, UP);
    // Both sides keep the console's clock: the distance between them is set once, and again only if the player's side was left behind.
    const int64_t behind = written - (at + (int64_t)count * DOWN / UP + HALF);
    if (at < 0 || behind < 1 || behind > 4 * DELAY) {
        at = std::max<int64_t>(0, written - DELAY - (int64_t)count * DOWN / UP);
        phase = 0;
    }
    for (size_t i = 0; i < count; i++) {
        const float *tap = &taps[(size_t)(phase * 2 * HALF)];
        float left = 0, right = 0;
        for (int k = 1 - HALF; k <= HALF; k++, tap++) {
            if (at + k < 0 || at + k >= written) continue;
            const Pair &pair = ring[(size_t)((at + k) % RING)];
            left += *tap * pair.left;
            right += *tap * pair.right;
        }
        mix[2 * i] += left * level / 32768;
        mix[2 * i + 1] += right * level / 32768;
        phase += DOWN;
        if (phase >= UP) { phase -= UP; at++; }
    }
}

}
