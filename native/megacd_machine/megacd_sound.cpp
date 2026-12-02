// The sound of a Mega-CD (Retro-Recomp's own code, MIT; the YM2612 is ymfm, BSD-3-Clause). See megacd_sound.h.
#include "megacd_sound.h"
#include "ymfm_opn.h"
#include <cstring>
#include <new>
#include <vector>

namespace {

#if RR_MEGACD_PAL
constexpr uint64_t MASTER = 53203424;
#else
constexpr uint64_t MASTER = 53693175;
#endif
constexpr uint64_t CLOCK = 12500000;                 // the CD unit's, on which every event is dated
constexpr uint64_t RATE = RR_MEGACD_AUDIO_RATE;
constexpr unsigned RING = 8192;                      // output samples under construction (0.18 s)

// The levels (docs/MEGACD.md, "Sound"). The YM2612 and the PSG leave as they do in our Mega Drive games: the same gains and the same first-order low-pass at about
// 2.84 kHz, the console's analogue output. The sample chip and the CD audio come in beside them, unfiltered, at half their full scale: one FM channel at its
// loudest is 4,096, a full-scale disc 16,384, the proportion Genesis Plus GX gives; MAME has the disc 3.7 dB higher and ares 6 dB lower.
constexpr int FM_NUMERATOR = 195, FM_DENOMINATOR = 256, CD_DIVISOR = 2, PSG_DIVISOR = 8;
// The PSG's level for each of its 16 attenuations, 2 dB a step, before PSG_DIVISOR.
constexpr int PSG_LEVEL[16] = {8191, 6506, 5168, 4105, 3261, 2590, 2057, 1634, 1298, 1031, 819, 651, 517, 411, 326, 0};

// One pole: out += the same weight of this input and the last one, in 1/65,536.
struct LowPass {
    int32_t before, out;
    template <int INPUT, int OUTPUT> int32_t next(int32_t in) {
        out = int32_t((int64_t(in + before) * INPUT + int64_t(out) * OUTPUT) / 65536);
        before = in;
        return out;
    }
};
LowPass fm_filter[2], psg_filter;

int64_t ring[RING][2];
uint64_t first;                                      // index of the next output sample to leave

// A level held since `at` (a clock), added to the output samples it covers by the part of each it covers.
struct Source {
    uint64_t at;
    int32_t left, right;
    void hold(uint64_t clock) {
        if (clock <= at) return;
        uint64_t from = at * RATE, to = clock * RATE;
        at = clock;
        if (!left && !right) return;
        while (from < to) {
            const uint64_t index = from / CLOCK;
            if (index >= first + RING) return;       // nobody took the sound for 0.18 s: dropped
            const uint64_t end = (index + 1) * CLOCK < to ? (index + 1) * CLOCK : to;
            if (index >= first) {
                ring[index % RING][0] += int64_t(left) * int64_t(end - from);
                ring[index % RING][1] += int64_t(right) * int64_t(end - from);
            }
            from = end;
        }
    }
    void level(uint64_t clock, int32_t l, int32_t r) { hold(clock); left = l; right = r; }
};
Source fm, psg, pcm, cdda;

// A chip's own ticks as clocks of the CD unit: `step` master clocks at a time, without drift.
struct Ticks {
    uint64_t next, rest;
    void advance(uint64_t step) {
        rest += step * CLOCK;
        next += rest / MASTER;
        rest %= MASTER;
    }
};
Ticks fm_ticks, psg_ticks;

ymfm::ymfm_interface bus;                            // the timers and the busy flag are the machine's (genesis_bus.c): nothing is asked here
alignas(ymfm::ym2612) unsigned char chip_memory[sizeof(ymfm::ym2612)];
ymfm::ym2612 *chip;

// The PSG of the Mega Drive: three square tones and a noise of 16 bits, taps 0 and 3, one step every 16 of its clocks.
struct Psg {
    uint16_t period[3], count[4], lfsr;
    uint8_t volume[4], noise, latch, out[4];
} tone;

void psg_write(uint8_t value) {
    if (value & 0x80) tone.latch = value >> 4 & 7;
    const unsigned channel = tone.latch >> 1;
    if (tone.latch & 1) tone.volume[channel] = value & 15;
    else if (channel == 3) { tone.noise = value & 7; tone.lfsr = 0x8000; }
    else if (value & 0x80) tone.period[channel] = uint16_t((tone.period[channel] & 0x3f0) | (value & 15));
    else tone.period[channel] = uint16_t((tone.period[channel] & 15) | (value & 63) << 4);
}
int32_t psg_step() {
    for (unsigned n = 0; n < 3; ++n)
        if (tone.count[n] <= 1) {
            tone.count[n] = tone.period[n] ? tone.period[n] : 1;
            tone.out[n] = tone.period[n] > 1 ? tone.out[n] ^ 1 : 1;          // a period of 0 or 1 is a constant level (played samples use it)
        } else --tone.count[n];
    if (tone.count[3] <= 1) {
        const unsigned rate = tone.noise & 3;
        tone.count[3] = rate == 3 ? (tone.period[2] ? tone.period[2] : 1) : uint16_t(16u << rate);
        tone.out[3] ^= 1;
        if (tone.out[3]) {
            const unsigned feedback = tone.noise & 4 ? (tone.lfsr ^ tone.lfsr >> 3) & 1 : tone.lfsr & 1;
            tone.lfsr = uint16_t(tone.lfsr >> 1 | feedback << 15);
        }
    } else --tone.count[3];
    int32_t sum = 0;
    for (unsigned n = 0; n < 3; ++n) sum += tone.out[n] ? PSG_LEVEL[tone.volume[n]] : -PSG_LEVEL[tone.volume[n]];
    return sum + (tone.lfsr & 1 ? PSG_LEVEL[tone.volume[3]] : -PSG_LEVEL[tone.volume[3]]);
}

// Both chips up to `clock`.
void run(uint64_t clock) {
    while (fm_ticks.next <= clock) {
        ymfm::ym2612::output_data out;
        chip->generate(&out, 1);
        const int32_t left = fm_filter[0].next<9484, 46568>(out.data[0] * FM_NUMERATOR / FM_DENOMINATOR);        // at 53,267 Hz
        const int32_t right = fm_filter[1].next<9484, 46568>(out.data[1] * FM_NUMERATOR / FM_DENOMINATOR);
        fm.level(fm_ticks.next, left, right);
        fm_ticks.advance(7 * 144);
    }
    while (psg_ticks.next <= clock) {
        const int32_t level = psg_filter.next<2517, 60504>(psg_step()) / PSG_DIVISOR;                            // at 223,722 Hz
        psg.level(psg_ticks.next, level, level);
        psg_ticks.advance(15 * 16);
    }
}

// What a state holds beside the YM2612's own block: after a take only the sample under construction has anything in it.
constexpr unsigned KEPT = 4;
struct Kept {
    int64_t ring[KEPT][2];
    uint64_t first;
    Source fm, psg, pcm, cdda;
    Ticks fm_ticks, psg_ticks;
    LowPass filter[3];
    Psg tone;
};
std::vector<uint8_t> block;                          // keeps its room from one state to the next

int16_t clamp(int64_t sum) {
    const int64_t value = sum / int64_t(CLOCK);
    return int16_t(value > 32767 ? 32767 : value < -32768 ? -32768 : value);
}

}  // namespace

extern "C" void rr_megacd_sound_reset(void) {
    std::memset(ring, 0, sizeof ring);
    first = 0;
    fm = psg = pcm = cdda = Source{};
    fm_ticks = psg_ticks = Ticks{};
    fm_filter[0] = fm_filter[1] = psg_filter = LowPass{};
    if (chip) chip->~ym2612();
    chip = new (chip_memory) ymfm::ym2612(bus);
    chip->reset();
    tone = Psg{};
    for (unsigned n = 0; n < 4; ++n) tone.volume[n] = 15;
    tone.lfsr = 0x8000;
}
extern "C" void rr_megacd_sound_pcm(void *, uint64_t clock, int16_t left, int16_t right) { pcm.level(clock, left / CD_DIVISOR, right / CD_DIVISOR); }
extern "C" void rr_megacd_sound_cdda(void *, uint64_t clock, int16_t left, int16_t right) { cdda.level(clock, left / CD_DIVISOR, right / CD_DIVISOR); }
extern "C" void rr_megacd_sound_chip(void *, uint64_t clock, uint8_t port, uint8_t value) {
    run(clock);
    if (port < 4) chip->write(port, value);
    else if (port == 4) psg_write(value);
}
extern "C" size_t rr_megacd_sound_take(uint64_t clock, int16_t *out, size_t frames) {
    run(clock);
    fm.hold(clock); psg.hold(clock); pcm.hold(clock); cdda.hold(clock);
    const uint64_t ready = clock * RATE / CLOCK;
    size_t count = 0;
    for (; first < ready && count < frames; ++first, ++count) {
        int64_t *sum = ring[first % RING];
        out[2 * count] = clamp(sum[0]);
        out[2 * count + 1] = clamp(sum[1]);
        sum[0] = sum[1] = 0;
    }
    return count;
}
extern "C" size_t rr_megacd_sound_state_bytes(void) {
    static size_t bytes;
    if (!bytes && chip) {
        ymfm::ymfm_saved_state state(block, true);
        chip->save_restore(state);
        bytes = block.size() + sizeof(Kept);
    }
    return bytes;
}
extern "C" void rr_megacd_sound_state_save(uint8_t *out) {
    Kept kept;
    std::memset(&kept, 0, sizeof kept);
    for (unsigned n = 0; n < KEPT; ++n) std::memcpy(kept.ring[n], ring[(first + n) % RING], sizeof kept.ring[n]);
    kept.first = first; kept.fm = fm; kept.psg = psg; kept.pcm = pcm; kept.cdda = cdda; kept.fm_ticks = fm_ticks; kept.psg_ticks = psg_ticks;
    kept.filter[0] = fm_filter[0]; kept.filter[1] = fm_filter[1]; kept.filter[2] = psg_filter; kept.tone = tone;
    std::memcpy(out, &kept, sizeof kept);
    ymfm::ymfm_saved_state state(block, true);
    chip->save_restore(state);
    std::memcpy(out + sizeof kept, block.data(), block.size());
}
extern "C" int rr_megacd_sound_state_load(const uint8_t *in, size_t size) {
    if (!chip || size != rr_megacd_sound_state_bytes()) return 0;
    Kept kept;
    std::memcpy(&kept, in, sizeof kept);
    std::memset(ring, 0, sizeof ring);
    first = kept.first; fm = kept.fm; psg = kept.psg; pcm = kept.pcm; cdda = kept.cdda; fm_ticks = kept.fm_ticks; psg_ticks = kept.psg_ticks;
    fm_filter[0] = kept.filter[0]; fm_filter[1] = kept.filter[1]; psg_filter = kept.filter[2]; tone = kept.tone;
    for (unsigned n = 0; n < KEPT; ++n) std::memcpy(ring[(first + n) % RING], kept.ring[n], sizeof kept.ring[n]);
    block.assign(in + sizeof kept, in + size);
    ymfm::ymfm_saved_state state(block, false);
    chip->save_restore(state);
    return 1;
}
